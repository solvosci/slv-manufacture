# Copyright 2026 Solvos Consultoría Informática
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import models


class StockMove(models.Model):
    _inherit = 'stock.move'

    def _is_reviewable_in_step(self, step):
        self.ensure_one()
        if step == 'pre_prod':
            return self.product_id.type == 'product'
        return True

    def _get_production_raw_moves(self):
        raw_moves = self.browse()
        visited = self.browse()
        pending = self
        while pending:
            visited |= pending
            dest_moves = pending.move_dest_ids - visited
            raw_moves |= dest_moves.filtered('raw_material_production_id')
            pending = dest_moves.filtered(lambda m: not m.raw_material_production_id)
        return raw_moves.filtered(lambda m: m.state not in ('done', 'cancel'))
