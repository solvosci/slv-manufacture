# © 2026 Solvos Consultoría Informática (<http://www.solvos.es>)
# License LGPL-3 - See http://www.gnu.org/licenses/lgpl-3.0.html

from odoo import models, _


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    def _action_done(self):
        res = super()._action_done()
        # NOTE: the criterion is the destination location of the picking (the
        # one chosen in the return wizard), NOT the final destination location
        # of each move, which could be a different one.
        for picking in self.filtered(
                lambda p: p.state == 'done'
                and p.location_dest_id.replenish_on_return):
            picking._replenish_after_return()
        return res

    def _replenish_after_return(self):
        self.ensure_one()

        def next_move(move):
            return move.move_dest_ids.filtered(
                lambda m: not m.origin_returned_move_id
                and m.state != 'cancel')[:1]

        qty_by_dest = {}
        for move in self.move_lines:
            orig = move.origin_returned_move_id
            if move.quantity_done <= 0 or not orig:
                continue
            dest = next_move(orig)
            while dest and dest.state == 'done':
                dest = next_move(dest)
            if dest:
                qty_by_dest[dest] = (
                    qty_by_dest.get(dest, 0.0) + move.quantity_done)
        if not qty_by_dest:
            return

        Procurement = self.env['procurement.group'].Procurement
        self.env['procurement.group'].run([
            Procurement(
                dest.product_id, qty, dest.product_uom, dest.location_id,
                dest.rule_id.name or "/", dest._prepare_procurement_origin(),
                dest.company_id, dest._prepare_procurement_values())
            for dest, qty in qty_by_dest.items()])

        origins = ", ".join(
            self.move_lines.origin_returned_move_id.picking_id.mapped('name'))
        for dest, qty in qty_by_dest.items():
            summary = _(
                "Replenishment from return %(ret)s (returned from %(orig)s "
                "to %(loc)s): %(product)s x %(qty)s %(uom)s.",
                ret=self.name, orig=origins,
                loc=self.location_dest_id.display_name,
                product=dest.product_id.display_name, qty=qty,
                uom=dest.product_uom.name)
            self.message_post(body=summary)
            for production in dest.group_id.mrp_production_ids:
                production.message_post(body=summary)
