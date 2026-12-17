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

    # def _replenish_chain(self, new_move, template, qty):
    #     chain = self.env['stock.move']
    #     for dest in template.move_dest_ids:
    #         if dest.origin_returned_move_id or dest.state == 'cancel':
    #             continue
    #         if (dest.raw_material_production_id or not dest.picking_id
    #                 or dest.state != 'done'):
    #             new_move.move_dest_ids = [(4, dest.id)]
    #             continue
    #         move = dest.copy({
    #             'picking_id': False,
    #             'picking_type_id': dest.picking_type_id.id,
    #             'product_uom_qty': qty,
    #             'date': fields.Datetime.now(),
    #             'procure_method': 'make_to_order',
    #             'move_orig_ids': [(4, new_move.id)],
    #         })
    #         chain |= move | self._replenish_chain(move, dest, qty)
    #     return chain

    # def _replenish_after_return(self):
    #     self.ensure_one()
    #     by_root = {}
    #     for move in self.move_lines:
    #         orig = move.origin_returned_move_id
    #         if (move.quantity_done > 0 and orig
    #                 and orig.group_id.mrp_production_ids):
    #             root = orig
    #             while root.move_orig_ids:
    #                 root = root.move_orig_ids[0]
    #             by_root[root] = by_root.get(root, 0.0) + move.quantity_done

    #     origins = ", ".join(
    #         self.move_lines.origin_returned_move_id.picking_id.mapped('name'))

    #     for root, qty in by_root.items():
    #         new_move = root.copy({
    #             'picking_id': False,
    #             'picking_type_id': root.picking_type_id.id,
    #             'product_uom_qty': qty,
    #             'date': fields.Datetime.now(),
    #             'procure_method': 'make_to_stock',
    #         })
    #         chain = self._replenish_chain(new_move, root, qty)
    #         confirmed = (new_move | chain)._action_confirm()
    #         confirmed._action_assign()

    #         pickings = confirmed.picking_id
    #         summary = _(
    #             "Replenishment from return %(ret)s (returned from %(orig)s to "
    #             "%(loc)s): %(product)s x %(qty)s %(uom)s. "
    #             "Transfers: %(pickings)s.",
    #             ret=self.name, orig=origins,
    #             loc=self.location_dest_id.display_name,
    #             product=root.product_id.display_name, qty=qty,
    #             uom=root.product_uom.name,
    #             pickings=", ".join(pickings.mapped('name')))

    #         for record in (*pickings, self, *root.group_id.mrp_production_ids):
    #             record.message_post(body=summary)
