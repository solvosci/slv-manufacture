# Copyright 2026 Solvos Consultoría Informática
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import models


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    def _get_step_review_fields(self):
        return {
            'pre_prod': 'mrp_logistics_review',
            'in_process': 'mrp_production_review',
            'post_prod': 'mrp_consumption_review',
        }

    def _action_done(self):
        res = super()._action_done()
        review_fields = self._get_step_review_fields()
        for picking in self.filtered(lambda p: p.mrp_step in review_fields):
            step = picking.mrp_step
            done_moves = picking.move_lines.filtered(
                lambda m: m.state == 'done'
                and m.quantity_done > 0
                and m._is_reviewable_in_step(step)
            )
            raw_moves = done_moves._get_production_raw_moves()
            review_field = review_fields[step]
            # The review checks are defined by ctm_mrp_ext.
            # this avoids errors in case the module is not installed.
            if review_field in raw_moves._fields:
                raw_moves.filtered(
                    lambda m: m._is_fully_delivered_in_step(step)
                ).write({review_field: True})
            if step == 'post_prod':
                raw_moves._fill_consumption()
        return res
