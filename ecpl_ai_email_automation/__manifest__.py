{
    'name': 'ECPL AI Email Automation',
    'version': '18.0.1.0.0',
    'category': 'Sales',
    'summary': 'AI-powered Sale Order creation from incoming emails',
    'description': """
        Automatically extracts product requirements from incoming emails using AI
        and creates corresponding Sale Orders with custom specifications.
    """,
    'author': 'Mit Bhavsar',
    'depends': ['sale', 'mail', 'base_automation'],
    'data': [
        'views/res_config_settings_views.xml',
        'views/fetchmail_server_views.xml',
        'data/automation_rule_data.xml',
    ],
    'installable': True,
    'application': False,
    'license': 'LGPL-3',
}
