# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import ValidationError
import logging

_logger = logging.getLogger(__name__)

class FetchmailServer(models.Model):
    _inherit = 'fetchmail.server'

    imap_folder = fields.Char(
        string='IMAP Folder',
        help='The IMAP folder/label to fetch emails from (e.g. "INBOX", "odoo_orders"). Default is INBOX.',
        default='INBOX'
    )

    def fetch_mail(self, raise_exception=True):
        """ 
        Overriding fetch_mail to support custom IMAP folders.
        Copied most logic from base for compatibility.
        """
        additionnal_context = {
            'fetchmail_cron_running': True
        }
        MailThread = self.env['mail.thread']
        for server in self:
            if server.server_type != 'imap' or not server.imap_folder:
                super(FetchmailServer, server).fetch_mail(raise_exception=raise_exception)
                continue

            _logger.info('start checking for new emails on %s server %s (Folder: %s)', 
                         server.server_type, server.name, server.imap_folder)
            
            additionnal_context['default_fetchmail_server_id'] = server.id
            count, failed = 0, 0
            imap_server = None
            
            try:
                imap_server = server.connect()
                # Use the custom folder
                status, folder_details = imap_server.select(server.imap_folder)
                if status != 'OK':
                    # If selection fails, list available folders to help the user
                    status_list, folders = imap_server.list()
                    folder_names = []
                    if status_list == 'OK':
                        for f in folders:
                            # Format usually: (Flags) "Delimiter" "Name"
                            # We just need the "Name" part
                            try:
                                folder_name = f.decode().split(' "/" ')[-1].strip('"')
                            except Exception:
                                folder_name = str(f)
                            folder_names.append(folder_name)
                    
                    error_msg = _("Could not select IMAP folder '%s'. Please check if it exists or is spelled correctly.") % server.imap_folder
                    if folder_names:
                        error_msg += _("\n\nAvailable folders on your server:\n%s") % ("\n".join("- " + fn for fn in folder_names))
                    
                    raise ValidationError(error_msg)
                
                result, data = imap_server.search(None, '(UNSEEN)')
                for num in data[0].split():
                    res_id = None
                    result, data = imap_server.fetch(num, '(RFC822)')
                    imap_server.store(num, '-FLAGS', '\\Seen')
                    try:
                        res_id = MailThread.with_context(**additionnal_context).message_process(
                            server.object_id.model, data[0][1], 
                            save_original=server.original, 
                            strip_attachments=(not server.attach)
                        )
                    except Exception:
                        _logger.info('Failed to process mail from %s server %s.', 
                                     server.server_type, server.name, exc_info=True)
                        failed += 1
                    imap_server.store(num, '+FLAGS', '\\Seen')
                    self._cr.commit()
                    count += 1
                _logger.info("Fetched %d email(s) on %s server %s; %d succeeded, %d failed.", 
                             count, server.server_type, server.name, (count - failed), failed)
            except Exception as e:
                if raise_exception:
                    raise ValidationError(_("Couldn't get your emails from folder %s. Error:\n%s") % (server.imap_folder, e)) from e
                else:
                    _logger.info("General failure when trying to fetch mail from %s server %s.", 
                                 server.server_type, server.name, exc_info=True)
            finally:
                if imap_server:
                    try:
                        # command CLOSE illegal in state AUTH, only allowed in states SELECTED
                        if hasattr(imap_server, 'state') and imap_server.state == 'SELECTED':
                            imap_server.close()
                        imap_server.logout()
                    except Exception:
                        _logger.warning('Failed to properly finish imap connection: %s.', server.name, exc_info=True)
            
            server.write({'date': fields.Datetime.now()})
        return True
