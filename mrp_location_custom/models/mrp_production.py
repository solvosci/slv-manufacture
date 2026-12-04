# Copyright 2026 Solvos Consultoría Informática
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools import html_escape

_CUSTOM_LOCATION_STEPS = {
    'custom_pre_prod_location_id': 'pre_prod',
    'custom_in_process_location_id': 'in_process',
    'custom_location_src_id': 'post_prod',
}


class MrpProduction(models.Model):
    _inherit = 'mrp.production'

    custom_pre_prod_location_id = fields.Many2one(
        comodel_name='stock.location',
        string='Pre-Prod-Check location',
        copy=False,
        help='First custom location of the order: the components are sent '
        'here from the main stock.',
    )
    custom_in_process_location_id = fields.Many2one(
        comodel_name='stock.location',
        string='In-Process location',
        copy=False,
        help='Second custom location of the order: the components wait here '
        'while they are physically manufactured.',
    )
    custom_location_src_id = fields.Many2one(
        comodel_name='stock.location',
        string='Post-Prod-Check location (source)',
        copy=False,
        help=(
            'Last custom location of the order and source location of its components. '
            'Generated automatically on creation when the operation type has '
            '"Custom source location per manufacturing order" enabled.'
        ),
    )
    custom_route_id = fields.Many2one(
        comodel_name='stock.location.route',
        string='Custom route for this MO',
        copy=False,
        help='When a MO has custom locations, a custom route is required as well.',
    )
    allow_close_with_leftovers = fields.Boolean(
        string='Allow closing with components left',
        copy=False,
        groups='mrp.group_mrp_manager',
        help='If checked, the order can be closed even if components remain in its '
        'custom locations. Only managers can change it.',
    )

    # -------------------------------------------------------------------------
    # Warehouse and operation type
    # -------------------------------------------------------------------------

    def _get_warehouse_pbm_location(self):
        """Pre-Production location of the warehouse of the operation type."""
        self.ensure_one()
        warehouse = self.picking_type_id.warehouse_id
        if warehouse and warehouse.pbm_loc_id:
            return warehouse.pbm_loc_id
        return False

    def _picking_type_uses_custom_location(self):
        self.ensure_one()
        return bool(self.picking_type_id.mrp_custom_src_location)

    def _get_default_src_location(self):
        self.ensure_one()
        picking_type = self.picking_type_id
        return picking_type.default_location_src_id or picking_type.warehouse_id.lot_stock_id

    # -------------------------------------------------------------------------
    # Custom locations
    # -------------------------------------------------------------------------

    def _get_custom_location_specs(self):
        """Custom locations as (field name, name prefix), in the order the
        components go through them."""
        return [
            ('custom_pre_prod_location_id', 'Pre-Prod-Check'),
            ('custom_in_process_location_id', 'In-Process'),
            ('custom_location_src_id', 'Post-Prod-Check'),
        ]

    def _get_custom_location_name(self, prefix):
        self.ensure_one()
        order_name = (self.name or _('New manufacturing order')).replace('/', '-')
        return '%s-%s' % (prefix, order_name)

    def _get_custom_locations(self):
        self.ensure_one()
        locations = self.env['stock.location']
        for field_name, _prefix in self._get_custom_location_specs():
            locations |= self[field_name]
        return locations

    def _create_custom_locations(self):
        """Create the custom locations and return the values to write on the
        order, or an empty dict if not applicable."""
        self.ensure_one()
        pbm_location = self._get_warehouse_pbm_location()
        if not pbm_location:
            return {}
        vals = {}
        for field_name, prefix in self._get_custom_location_specs():
            name = self._get_custom_location_name(prefix)
            vals[field_name] = self.env['stock.location'].sudo().create({
                'name': name,
                'location_id': pbm_location.id,
                'usage': 'internal',
                'active': True,
                'company_id': self.company_id.id,
                'production_id': self.id,
                'mrp_step': _CUSTOM_LOCATION_STEPS[field_name],
                'comment': _(
                    'Custom location %(location)s for manufacturing order %(order)s'
                ) % {'location': name, 'order': self.name},
            }).id
        vals['location_src_id'] = vals['custom_location_src_id']
        return vals

    def _update_draft_raw_moves_location(self):
        self.ensure_one()
        self.move_raw_ids.filtered(lambda m: m.state == 'draft').write({
            'location_id': self.location_src_id.id,
        })

    def _set_custom_locations(self):
        for production in self:
            vals = production._create_custom_locations()
            if vals:
                production.write(vals)
                production._update_draft_raw_moves_location()

    def _unset_custom_locations(self):
        """Archive the custom locations and restore the default source location."""
        for production in self:
            production._archive_custom_locations()
            default_src = production._get_default_src_location()
            vals = {
                field_name: False
                for field_name, _prefix in production._get_custom_location_specs()
            }
            if default_src:
                vals['location_src_id'] = default_src.id
            production.write(vals)
            production._update_draft_raw_moves_location()

    # -------------------------------------------------------------------------
    # Locations of other orders (duplicated orders)
    # -------------------------------------------------------------------------

    def _is_foreign_custom_location(self, location):
        """True if the location was created for another manufacturing order."""
        self.ensure_one()
        return bool(location.production_id) and location.production_id != self

    def _reset_foreign_custom_locations(self):
        """An order must not use the temporary locations of another one, which is
        what happens when it is duplicated from an order that had them."""
        for production in self:
            if production._is_foreign_custom_location(production.location_src_id):
                production.location_src_id = production._get_default_src_location()
            moves = production.move_raw_ids.filtered(
                lambda m: m.state == 'draft'
                and production._is_foreign_custom_location(m.location_id)
            )
            moves.write({'location_id': production.location_src_id.id})

    # -------------------------------------------------------------------------
    # Archiving and leftovers
    # -------------------------------------------------------------------------

    def _archive_custom_locations(self):
        """Archive the empty custom locations and return the quants left in the
        others."""
        leftovers = self.env['stock.quant']
        for production in self:
            locations = production._get_custom_locations().filtered('active')
            quants = production._get_custom_leftover_quants()
            (locations - quants.location_id).sudo().write({'active': False})
            if quants:
                production._post_leftovers_message(quants)
            leftovers |= quants
        return leftovers

    def _get_leftovers_by_location(self, quants):
        """{location: ['Product [lot]: qty uom', ...]}"""
        result = {}
        for location in quants.location_id:
            result[location] = [
                '%s%s: %g %s' % (
                    quant.product_id.display_name,
                    ' [%s]' % quant.lot_id.name if quant.lot_id else '',
                    quant.quantity,
                    quant.product_uom_id.name,
                )
                for quant in quants.filtered(lambda q: q.location_id == location)
            ]
        return result

    def _post_leftovers_message(self, quants):
        self.ensure_one()
        items = ''.join(
            '<li><b>%s</b><ul>%s</ul></li>' % (
                html_escape(location.display_name),
                ''.join('<li>%s</li>' % html_escape(line) for line in lines),
            )
            for location, lines in self._get_leftovers_by_location(quants).items()
        )
        self.message_post(body=_(
            'These custom locations could not be archived because they still hold '
            'components:'
        ) + '<ul>%s</ul>' % items)

    def _get_leftovers_notification(self, quants):
        lines = [
            '%s: %s' % (location.display_name, ', '.join(lines))
            for location, lines in self._get_leftovers_by_location(quants).items()
        ]
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Components left in the custom locations'),
                'message': ' | '.join(lines),
                'type': 'warning',
                'sticky': True,
                'next': {'type': 'ir.actions.act_window_close'},
            },
        }

    def _get_custom_leftover_quants(self):
        """Quants still held in the active custom locations of the order."""
        self.ensure_one()
        locations = self._get_custom_locations().filtered('active')
        return self.env['stock.quant'].sudo().search([
            ('location_id', 'in', locations.ids),
            ('quantity', '!=', 0),
        ])

    def _check_no_leftovers_to_close(self):
        """Block the closing while components remain in the custom locations,
        unless a manager has allowed it. It is called after the closing: the
        error rolls it back, and only then is the consumption of the order known."""
        # Orders that create a backorder keep the components for the rest of the units
        backorder_ids = self.env.context.get('mo_ids_to_backorder') or []
        errors = []
        for production in self.filtered(
            lambda p: p.id not in backorder_ids and not p.sudo().allow_close_with_leftovers
        ):
            quants = production._get_custom_leftover_quants()
            if quants:
                detail = '\n'.join(
                    '%s: %s' % (location.display_name, ', '.join(lines))
                    for location, lines in production._get_leftovers_by_location(quants).items()
                )
                errors.append('%s\n%s' % (production.name, detail))
        if errors:
            raise ValidationError(_(
                'The manufacturing order cannot be closed because there are still '
                'components in its custom locations. Move or return them, or ask a '
                'manager to allow closing with components left.\n\n%s'
            ) % '\n\n'.join(errors))

    # -------------------------------------------------------------------------
    # Custom route
    # -------------------------------------------------------------------------

    def _get_first_step_procure_method(self):
        """Supply method of the first step (Stock -> Pre-Prod-Check).

        'mts_else_mto' takes from stock when it is available and, if not, triggers
        the supply rule of the product (manufacture, buy...) in the main stock.
        """
        self.ensure_one()
        return 'mts_else_mto'

    def _get_custom_route_steps(self):
        self.ensure_one()
        warehouse = self.picking_type_id.warehouse_id
        pre_prod = self.custom_pre_prod_location_id
        in_process = self.custom_in_process_location_id
        post_prod = self.custom_location_src_id
        return [
            (warehouse.lot_stock_id, pre_prod, warehouse.pbm_type_id, self._get_first_step_procure_method()),
            (pre_prod, in_process, warehouse.manu_type_id.component_transfer_type_id, 'make_to_order'),
            (in_process, post_prod, warehouse.manu_type_id.component_transfer_type_id, 'make_to_order'),
            (post_prod, warehouse._get_production_location(), self.picking_type_id, 'make_to_order'),
        ]

    def _create_custom_route(self):
        """Create a dedicated route for this order, with one pull rule per step."""
        self.ensure_one()
        warehouse = self.picking_type_id.warehouse_id
        route = self.env['stock.location.route'].sudo().create({
            'name': '%s: Select components and then produce (%s)' % (warehouse.name, self.name),
            'sequence': 1000,
            'company_id': self.company_id.id,
            'warehouse_selectable': True,
            'warehouse_ids': [(4, warehouse.id)],
        })
        steps = self._get_custom_route_steps()
        for sequence, (src, dest, picking_type, procure_method) in enumerate(steps, start=1):
            self.env['stock.rule'].sudo().create({
                'name': '%s: %s → %s' % (warehouse.code, src.name, dest.name),
                'route_id': route.id,
                'action': 'pull',
                'procure_method': procure_method,
                'location_src_id': src.id,
                'location_id': dest.id,
                'picking_type_id': picking_type.id,
                'warehouse_id': warehouse.id,
                'group_propagation_option': 'propagate',
                'company_id': self.company_id.id,
                'sequence': sequence * 10,
            })
        self.custom_route_id = route

    def _archive_custom_route(self):
        routes = self.custom_route_id.sudo()
        routes.rule_ids.write({'active': False})
        routes.write({'active': False})

    # -------------------------------------------------------------------------
    # Work orders
    # -------------------------------------------------------------------------

    def _get_workorder_start_step(self):
        """Step whose transfer must have delivered components before the work
        orders of the order can start."""
        return 'in_process'

    def _check_workorders_can_start(self):
        for production in self.filtered('custom_location_src_id'):
            if not production.procurement_group_id:
                continue
            step = production._get_workorder_start_step()
            delivered = self.env['stock.move.line'].sudo().search_count([
                ('picking_id.group_id', '=', production.procurement_group_id.id),
                ('picking_id.mrp_step', '=', step),
                ('state', '=', 'done'),
                ('qty_done', '>', 0),
            ])
            if not delivered:
                label = dict(self.env['stock.location']._fields['mrp_step'].selection)[step]
                raise UserError(_(
                    'The work orders of %(order)s cannot start until at least one '
                    'component has been delivered in the step "%(step)s".'
                ) % {'order': production.name, 'step': label})

    # -------------------------------------------------------------------------
    # ORM overrides
    # -------------------------------------------------------------------------

    @api.model_create_multi
    def create(self, vals_list):
        # Super first, so the sequence name is already set when used in the locations
        productions = super().create(vals_list)
        productions.filtered(
            lambda p: p._picking_type_uses_custom_location()
        )._set_custom_locations()
        productions._reset_foreign_custom_locations()
        return productions

    def write(self, vals):
        if 'picking_type_id' not in vals:
            return super().write(vals)
        pre_state = {
            production.id: (
                production._picking_type_uses_custom_location(),
                production._get_warehouse_pbm_location(),
            )
            for production in self.filtered(lambda p: p.state == 'draft')
        }
        result = super().write(vals)
        for production in self.filtered(lambda p: p.id in pre_state):
            had_custom, old_pbm = pre_state[production.id]
            uses_custom = production._picking_type_uses_custom_location()
            new_pbm = production._get_warehouse_pbm_location()
            if had_custom and not uses_custom:
                production._unset_custom_locations()
            elif uses_custom and not had_custom:
                production._set_custom_locations()
            elif uses_custom and new_pbm and new_pbm != old_pbm:
                # Warehouse changed: the locations must hang from the new one
                production._unset_custom_locations()
                production._set_custom_locations()
        return result

    def action_confirm(self):
        for production in self.filtered(
            lambda p: p.custom_location_src_id and not p.custom_route_id
        ):
            production._create_custom_route()
        return super().action_confirm()

    def _action_cancel(self):
        res = super()._action_cancel()
        custom = self.filtered('custom_location_src_id')
        custom._archive_custom_route()
        custom._archive_custom_locations()
        return res

    def button_mark_done(self):
        action = super().button_mark_done()
        # A dict is a wizard (consumption, backorder...): the order is not closed yet
        if isinstance(action, dict):
            return action
        custom = self.filtered('custom_location_src_id')
        custom._check_no_leftovers_to_close()
        custom._archive_custom_route()
        leftovers = custom._archive_custom_locations()
        if leftovers:
            return self._get_leftovers_notification(leftovers)
        return action

    # -------------------------------------------------------------------------
    # Onchange for UX
    # -------------------------------------------------------------------------

    @api.onchange('picking_type_id')
    def _onchange_picking_type_custom_location(self):
        if self.state != 'draft':
            return

        now_uses_custom = self._picking_type_uses_custom_location()
        had_custom = bool(self.custom_location_src_id)

        if not had_custom and now_uses_custom:
            return {
                'warning': {
                    'title': _('Custom source location'),
                    'message': _(
                        'On save, dedicated Pre-Production locations will be created '
                        'automatically for this order under warehouse "%s".'
                    ) % self.picking_type_id.warehouse_id.name,
                }
            }

        if had_custom and not now_uses_custom:
            return {
                'warning': {
                    'title': _('Custom source location'),
                    'message': _(
                        'On save, the custom locations of this order will be archived '
                        '(provided they hold no stock) and the source location restored.'
                    ),
                }
            }

        if had_custom and now_uses_custom:
            old_pbm = self.custom_location_src_id.location_id
            new_pbm = self._get_warehouse_pbm_location()
            if old_pbm and new_pbm and old_pbm.id != new_pbm.id:
                return {
                    'warning': {
                        'title': _('Custom source location'),
                        'message': _(
                            'The warehouse has changed. On save, the current custom '
                            'locations will be archived and new ones will be created '
                            'under "%s".'
                        ) % new_pbm.display_name,
                    }
                }
