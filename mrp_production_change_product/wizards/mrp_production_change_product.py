# © 2026 Solvos Consultoría Informática (<http://www.solvos.es>)
# License LGPL-3 - See http://www.gnu.org/licenses/lgpl-3.0.html
from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import html_escape


class MrpProductionChangeProduct(models.TransientModel):
    _name = "mrp.production.change.product"
    _description = "Change Manufacturing Order Product"

    production_id = fields.Many2one(
        comodel_name="mrp.production",
        string="Manufacturing Order",
        required=True,
        readonly=True,
        ondelete="cascade",
    )
    company_id = fields.Many2one(
        comodel_name="res.company",
        related="production_id.company_id",
        string="Company",
    )
    old_product_id = fields.Many2one(
        comodel_name="product.product",
        related="production_id.product_id",
        string="Current Product",
    )
    product_uom_category_id = fields.Many2one(
        comodel_name="uom.category",
        related="production_id.product_uom_id.category_id",
        string="Product UoM Category",
    )
    new_product_id = fields.Many2one(
        comodel_name="product.product",
        string="New Product",
        required=True,
    )
    new_product_tmpl_id = fields.Many2one(
        comodel_name="product.template",
        related="new_product_id.product_tmpl_id",
        string="New Product Template",
    )
    bom_id = fields.Many2one(
        comodel_name="mrp.bom",
        string="Bill of Materials",
        compute="_compute_bom_id",
        store=True,
        readonly=False,
    )
    log_in_chatter = fields.Boolean(string="Log in Chatter", default=False)

    @api.depends("new_product_id", "company_id")
    def _compute_bom_id(self):
        bom_model = self.env["mrp.bom"]
        for wizard in self:
            bom_by_product = bom_model._bom_find(
                wizard.new_product_id,
                picking_type=wizard.production_id.picking_type_id,
                company_id=wizard.company_id.id,
                bom_type="normal",
            )
            wizard.bom_id = bom_by_product[wizard.new_product_id]

    @api.model
    def _get_chained_moves(self, moves):
        """All the moves downstream of the given ones, at any depth"""
        chained = self.env["stock.move"]
        pending = moves.move_dest_ids
        while pending:
            chained |= pending
            pending = pending.move_dest_ids - chained
        return chained

    def _get_lots_mapping(self, lots):
        """Decide what happens to each lot when moving to the new product.

        :return: tuple (lots whose product is changed in place,
                        dict lot -> lot to use instead, empty if none)
        """
        new_product = self.new_product_id
        lots_to_change = lots.browse()
        replacements = {}
        existing_lots = self.env["stock.production.lot"].search(
            [
                ("product_id", "=", new_product.id),
                ("company_id", "in", lots.company_id.ids),
                ("name", "in", lots.mapped("name")),
            ]
        )
        for lot in lots:
            if new_product.tracking == "none":
                # Lots make no sense for a non tracked product
                replacements[lot] = lots.browse()
                continue
            existing = existing_lots.filtered(
                lambda x: x.name == lot.name and x.company_id == lot.company_id
            )
            if not existing:
                lots_to_change |= lot
            elif new_product.tracking == "serial":
                raise UserError(
                    _("The serial number %(lot)s already exists for the product %(product)s.")
                    % {"lot": lot.name, "product": new_product.display_name}
                )
            else:
                replacements[lot] = existing
        return lots_to_change, replacements

    def action_confirm(self):
        self.ensure_one()
        production = self.production_id
        new_product = self.new_product_id
        old_product = production.product_id
        if production.state != "to_close":
            raise UserError(
                _("The product can only be changed for manufacturing orders in state 'To Close'.")
            )
        if self.bom_id and self.bom_id.product_tmpl_id != self.new_product_tmpl_id:
            raise UserError(
                _("The selected bill of materials does not belong to the new product.")
            )
        finished_moves = production.move_finished_ids.filtered(
            lambda m: m.product_id == old_product and m.state not in ("done", "cancel")
        )
        chained_moves = self._get_chained_moves(finished_moves).filtered(
            lambda m: m.product_id == old_product
        )
        started_moves = chained_moves.filtered(
            lambda m: m.state not in ("draft", "waiting", "confirmed")
        )
        if started_moves:
            raise UserError(
                _("The chained move %s has already started, so its product cannot be changed.")
                % started_moves[0].display_name
            )
        move_lines = finished_moves.move_line_ids
        lots = production.lot_producing_id | move_lines.lot_id
        lots_to_change, replacements = self._get_lots_mapping(lots)
        lines_by_lot = {
            lot: move_lines.filtered(lambda ml: ml.lot_id == lot) for lot in lots
        }
        # Odoo forbids changing the product of a non draft move line, but the
        # finished lines are not reserved, so it is safe to skip that check.
        # Besides, the product of a line must match the one of its lot, and a lot
        # cannot change its product while lines of another product use it, so the
        # lines are temporarily released from their lots
        move_lines_nocheck = move_lines.with_context(bypass_reservation_update=True)
        move_lines_nocheck.write({"product_id": new_product.id, "lot_id": False})
        # Odoo refuses this if the lot is still used by moves of other products
        lots_to_change.write({"product_id": new_product.id})
        for lot, lines in lines_by_lot.items():
            lines.with_context(bypass_reservation_update=True).write(
                {"lot_id": replacements.get(lot, lot).id}
            )
        (finished_moves | chained_moves).write({"product_id": new_product.id})
        production_vals = {"product_id": new_product.id, "bom_id": self.bom_id.id}
        if production.lot_producing_id in replacements:
            production_vals["lot_producing_id"] = replacements[
                production.lot_producing_id
            ].id
        production.write(production_vals)
        if self.log_in_chatter:
            production.message_post(
                body=_("Product changed from %(old)s to %(new)s.")
                % {
                    "old": html_escape(old_product.display_name),
                    "new": html_escape(new_product.display_name),
                }
            )
        return {"type": "ir.actions.act_window_close"}
