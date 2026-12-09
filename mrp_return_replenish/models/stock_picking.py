# © 2026 Solvos Consultoría Informática (<http://www.solvos.es>)
# License LGPL-3 - See http://www.gnu.org/licenses/lgpl-3.0.html

from odoo import fields, models, _


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    def _action_done(self):
        res = super()._action_done()
        for picking in self.filtered(
                lambda p: p.state == 'done'
                and p.location_dest_id.replenish_on_return):
            picking._replenish_after_return()
        return res

    def _replenish_chain(self, new_move, template, qty):
        chain = self.env['stock.move']
        for dest in template.move_dest_ids:
            if dest.origin_returned_move_id or dest.state == 'cancel':
                continue
            if (dest.raw_material_production_id or not dest.picking_id
                    or dest.state != 'done'):
                new_move.move_dest_ids = [(4, dest.id)]
                continue
            move = dest.copy({
                'picking_id': False,
                'picking_type_id': dest.picking_type_id.id,
                'product_uom_qty': qty,
                'date': fields.Datetime.now(),
                'procure_method': 'make_to_order',
                'move_orig_ids': [(4, new_move.id)],
            })
            chain |= move | self._replenish_chain(move, dest, qty)
        return chain

    def _replenish_after_return(self):
        self.ensure_one()
        by_root = {}
        for move in self.move_lines:
            orig = move.origin_returned_move_id
            if (move.quantity_done > 0 and orig
                    and orig.group_id.mrp_production_ids):
                root = orig
                while root.move_orig_ids:
                    root = root.move_orig_ids[0]
                by_root[root] = by_root.get(root, 0.0) + move.quantity_done

        origins = ", ".join(
            self.move_lines.origin_returned_move_id.picking_id.mapped('name'))

        for root, qty in by_root.items():
            new_move = root.copy({
                'picking_id': False,
                'picking_type_id': root.picking_type_id.id,
                'product_uom_qty': qty,
                'date': fields.Datetime.now(),
                'procure_method': 'make_to_stock',
            })
            chain = self._replenish_chain(new_move, root, qty)
            confirmed = (new_move | chain)._action_confirm()
            confirmed._action_assign()

            pickings = confirmed.picking_id
            summary = _(
                "Replenishment from return %(ret)s (returned from %(orig)s to "
                "%(loc)s): %(product)s x %(qty)s %(uom)s. "
                "Transfers: %(pickings)s.",
                ret=self.name, orig=origins,
                loc=self.location_dest_id.display_name,
                product=root.product_id.display_name, qty=qty,
                uom=root.product_uom.name,
                pickings=", ".join(pickings.mapped('name')))

            for record in (*pickings, self, *root.group_id.mrp_production_ids):
                record.message_post(body=summary)
