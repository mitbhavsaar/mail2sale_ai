# -*- coding: utf-8 -*-
from odoo import models, fields, api


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    groq_api_key = fields.Char(
        string='Groq API Key',
        help='Enter your Groq API key'
    )
    groq_model = fields.Char(
        string='Groq Model',
        help='Enter the Groq model to use (e.g., llama-3.3-70b-versatile)',
        default='llama-3.3-70b-versatile'
    )

    @api.model
    def get_values(self):
        """Retrieve the Groq settings from system parameters"""
        res = super(ResConfigSettings, self).get_values()
        params = self.env['ir.config_parameter'].sudo()
        res.update(
            groq_api_key=params.get_param('groq.api.key', default=''),
            groq_model=params.get_param('groq.model', default='llama-3.3-70b-versatile')
        )
        return res

    def set_values(self):
        """Save the Groq settings to system parameters"""
        super(ResConfigSettings, self).set_values()
        params = self.env['ir.config_parameter'].sudo()
        params.set_param('groq.api.key', self.groq_api_key or '')
        params.set_param('groq.model', self.groq_model or 'llama-3.3-70b-versatile')
