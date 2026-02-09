from odoo import models, fields, api, _
from odoo.exceptions import ValidationError, UserError
import logging
from ..services.spoolman_api import SpoolmanAPI
from odoo.tools import float_compare

_logger = logging.getLogger(__name__)

# -------------------------
# PARTNERS
# -------------------------
class ResPartner(models.Model):
    _inherit = 'res.partner'

    spoolman_id = fields.Integer(
        string='Spoolman Vendor ID',
        copy=False
    )

# -------------------------
# PRODUCT TEMPLATE
# -------------------------
class ProductTemplate(models.Model):
    _inherit = 'product.template'

    # ===== Spoolman =====
    is_spool = fields.Boolean(
        string="Es Bobina",
        help="Filamento físico real controlado por Spoolman"
    )

    spoolman_id = fields.Integer(
        string='Spoolman Bobina ID',
        copy=False
    )

    # ===== Producto virtual para coste =====
    spool_product_id = fields.Many2one(
        "product.product",
        string="Producto de consumo (LdM)",
        domain="[('type','=','consu')]",
        help="Producto virtual usado solo para cálculo de costes"
    )

    # -------------------------
    # ONCHANGE
    # -------------------------
    @api.onchange("is_spool")
    def _onchange_is_spool	(self):
        """
        El filamento real:
        - Nunca debe ser almacenable
        - Siempre debe ser trazable por lote
        """
        if self.is_spool:
            self.type = "consu"
            self.tracking = "lot"

    @api.onchange("spool_product_id")
    def _onchange_spool_product_id(self):
        """
        Copia el coste desde el producto virtual
        """
        if self.spool_product_id:
            self.standard_price = self.spool_product_id.standard_price


    def button_sync_spool(self):
        """
        Botón manual para sincronizar la bobina del producto actual.
        """
        for product in self:
            spoolman_id = product.spoolman_id
            if spoolman_id:
                self.env['stock.lot'].sync_spools_from_spoolman_by_id(spoolman_id)

        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": "Spoolman",
                "message": f"Bobina Sincronizada",
                "type": "success",
                "sticky": False,
                "next": {
                    "type": "ir.actions.client",
                    "tag": "reload",
                },
            },
        }

# -------------------------
# BLOQUEO DE USO EN LdM
# -------------------------
class MrpBomLine(models.Model):
    _inherit = "mrp.bom.line"

# -------------------------
# MRP PRODUCTION
# -------------------------
class MrpProduction(models.Model):
    _inherit = 'mrp.production'

    def button_mark_done(self):
        """
        Al marcar como hecha, forzamos la sincronización para corregir
        la resta teórica que hace Odoo con el valor real de Spoolman.
        """
        res = super().button_mark_done()
        self._sync_used_spools()
        return res

    def _sync_used_spools(self):
        """
        Sincroniza las bobinas utilizadas en la producción actual.
        
        Recorre las IDs de las bobinas utilizadas en la producción actual,
        y llama a `sync_spools_from_spoolman_by_id` para cada una de ellas.
        """
        spool_ids = set()
        for move in self.move_raw_ids:
            for line in move.move_line_ids:
                if line.lot_id and line.product_id.product_tmpl_id.is_spool:
                    if line.lot_id.spoolman_id:
                        spool_ids.add(line.lot_id.spoolman_id)
        
        for sid in spool_ids:
            self.env['stock.lot'].sync_spools_from_spoolman_by_id(sid)

# -------------------------
# LOTES / BOBINAS
# -------------------------
class StockLot(models.Model):
    _inherit = 'stock.lot'

    spoolman_id = fields.Integer(string='Spoolman Spool ID', copy=False)
    remaining_weight = fields.Float(string="Peso restante (kg)", copy=False)
    is_spool = fields.Boolean(related="product_id.is_spool", string="Es Bobina")

    @api.model
    def _get_spoolman_api(self):
        """
        Devuelve la instancia de la API de Spoolman configurada en el sistema.

        Devuelve None si la URL de Spoolman no ha sido configurada.
        """
        url = self.env['ir.config_parameter'].sudo().get_param('spoolman.url')
        if not url :
            return None
        return SpoolmanAPI(url)


    @api.model
    def sync_spools_from_spoolman(self):
        """
        Sincroniza todas las bobinas de Spoolman con Odoo.
        
        La sincronización se hace mediante la API de Spoolman.
        """
        api_url = self.env['ir.config_parameter'].sudo().get_param('spoolman.url')
        if not api_url:
            _logger.warning("Spoolman API no configurada")
            return
        
        api = SpoolmanAPI(api_url)

        spools = api.list_spools()

        for spool in spools:
            self._sync_spool(spool)

    @api.model
    def sync_spools_from_spoolman_by_id(self, spoolman_id):
        """
        Sincroniza una sola bobina desde Spoolman por ID.
        """
        api = self._get_spoolman_api()
        if not api:
            _logger.warning("Spoolman API no configurada")
            return False

        spool = api.get_spool(spoolman_id)
        if not spool:
            _logger.warning("Bobina Spoolman %s no encontrada", spoolman_id)
            return False

        self._sync_spool(spool)
        return True

    @api.model
    def sync_spool_usage_from_webhook(self, spoolman_spool_id, remaining_weight):
        """
        Actualiza el peso de una bobina directamente (ej. desde un Webhook).
        No consulta la API de Spoolman, usa el dato recibido.
        
        :param spoolman_spool_id: ID de la bobina en Spoolman
        :param remaining_weight: Peso restante en gramos
        """
        lot = self.search([('spoolman_id', '=', spoolman_spool_id)], limit=1)
        if not lot:
            _logger.warning("Webhook: Bobina Spoolman %s no encontrada en Odoo", spoolman_spool_id)
            return False

        remaining_kg = remaining_weight / 1000.0
        lot.remaining_weight = remaining_kg
        
        # Ajuste de inventario
        self._apply_inventory_adjustment(lot, remaining_kg)
        return True

    def _sync_spool(self, spool):
        """
        Sincroniza una sola bobina desde Spoolman.

        Recibe un dict con la bobina de Spoolman y la sincroniza con Odoo.
        La sincronización se hace mediante la API de Spoolman.

        :param spool: Dict con la bobina de Spoolman
        :type spool: dict
        """
        spool_id = spool.get('id')
        remaining_g = spool.get('remaining_weight', 0.0)
        remaining_kg = remaining_g / 1000.0

        lot = self.env['stock.lot'].with_context(active_test=False).sudo().search(
            [('spoolman_id', '=', spool_id)], limit=1
        )

        filament = spool.get('filament', {})
        name = filament.get('name', '')
        vendor = filament.get('vendor', {}).get('name', 'Unknown')
        material = filament.get('material', '')
        lot_nr = spool.get('lot_nr', '')
        raw_name = f"Bobina ({spool_id}) {vendor} {name} {material}".strip()
        # Quitar palabras duplicadas manteniendo el orden
        seen = set()
        parts = []
        for word in raw_name.split():
            key = word.lower()
            if key in seen:
                continue
            seen.add(key)
            parts.append(word)
        product_name = " ".join(parts)
        price = spool.get('price', filament.get('price', 0.0))
        archived = spool.get('archived', False)

        # --------------------------------
        # PRODUCTO = BOBINA
        # --------------------------------
        product_tmpl = self.env['product.template'].with_context(active_test=False).search(
            [('spoolman_id', '=', spool_id)], limit=1
        )

        barcode = f"{lot_nr}-{spool_id}"
        
        vals_product = {
            'name': product_name,
            'spoolman_id': spool_id,
            'is_spool': True,
            'type': 'consu',
            'tracking': 'lot',
            'list_price': 0.0,
            'standard_price': price,
            'active': not archived,
            'barcode': barcode,
            'sale_ok': False,
            'purchase_ok': True,
            'is_storable': True,
            'uom_id': self.env.ref('uom.product_uom_kgm').id,
        }

        if product_tmpl:
            company = product_tmpl.company_id or self.env.company
            product_tmpl.sudo().with_company(company).write(vals_product)
        else:
            company = self.env.company
            product_tmpl = self.env['product.template'].sudo().with_company(company).create(vals_product)

        product = product_tmpl.product_variant_id or product_tmpl.product_variant_ids[:1]
        if not product:
            product_tmpl._create_variant_ids()
            product = product_tmpl.product_variant_id or product_tmpl.product_variant_ids[:1]
        if not product:
            return
        
        if price is not None:
            company = product_tmpl.company_id or self.env.company
            product_tmpl.sudo().with_company(company).write({'standard_price': price})
            product.sudo().with_company(company).write({'standard_price': price})

        # --------------------------------
        # LOTE (1 a 1)
        # --------------------------------
        lot = self.env['stock.lot'].with_context(active_test=False).sudo().search(
            [('spoolman_id', '=', spool_id)], limit=1
        )

        if not lot:
            lot = self.env['stock.lot'].sudo().create({
                'product_id': product.id,
                'spoolman_id': spool_id,
            })

        # Actualizar peso del lote
        lot.remaining_weight = remaining_kg

        # Ajuste real de stock por bobina (cantidad en Kg)
        self._apply_inventory_adjustment(lot, remaining_kg)

    def _apply_inventory_adjustment(self, lot, remaining_kg):
        """
        Ajusta el stock real del lote a la cantidad restante (Kg).
        """
        if not lot or not lot.product_id:
            return

        # Solo para bobinas Spoolman
        if not lot.product_id.product_tmpl_id.is_spool:
            return

        location = self.env.ref('stock.stock_location_stock')

        quant = self.env['stock.quant'].sudo().search([
            ('product_id', '=', lot.product_id.id),
            ('lot_id', '=', lot.id),
            ('location_id', '=', location.id),
        ], limit=1)

        if not quant:
            quant = self.env['stock.quant'].sudo().create({
                'product_id': lot.product_id.id,
                'lot_id': lot.id,
                'location_id': location.id,
            })

        # Inventario: fijar cantidad y aplicar ajuste
        quant.sudo().inventory_quantity = remaining_kg
        quant.sudo().action_apply_inventory()
        
# -------------------------
# SETTINGS
# -------------------------
class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    spoolman_url = fields.Char(
        string="Spoolman URL",
        config_parameter="spoolman.url"
    )

    spoolman_sync_interval = fields.Integer(
        string="Intervalo de sincronización (minutos)",
        default=5,
        config_parameter="spoolman.sync_interval"
    )

    @api.model
    def get_values(self):
        """
        Devuelve un diccionario con los valores de configuración de Spoolman.
        
        Los valores son:
        - spoolman_sync_interval: Intervalo de sincronización en minutos.
        
        @return dict
        """
        res = super().get_values()
        param = self.env["ir.config_parameter"].sudo()

        res["spoolman_sync_interval"] = int(
            param.get_param("spoolman.sync_interval", default=5)
        )
        return res

    def set_values(self):
        """
        Establece los valores de configuración de Spoolman.

        Se establecen los siguientes valores:
        - spoolman_sync_interval: Intervalo de sincronización en minutos.

        Se crea o se actualiza la tarea programada para la sincronización de Spoolman
        con el intervalo establecido.

        @return None
        """
        super().set_values()
        param = self.env["ir.config_parameter"].sudo()

        interval = self.spoolman_sync_interval or 5
        param.set_param("spoolman.sync_interval", interval)

        cron = self.env.ref(
            "spoolman_integration.ir_cron_spoolman_sync",
            raise_if_not_found=False
        )
        if cron:
            cron.write({
                "interval_number": interval,
                "interval_type": "minutes",
            })
