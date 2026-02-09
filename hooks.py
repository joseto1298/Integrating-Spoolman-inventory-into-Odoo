from odoo import api, SUPERUSER_ID


def post_init_hook(env):
    if not env:
        return
    if not isinstance(env, api.Environment):
        env = api.Environment(env.cr, SUPERUSER_ID, {})

    # El módulo 'uom' ya está en 'depends' del __manifest__.py, 
    # por lo que Odoo lo instalará automáticamente.
