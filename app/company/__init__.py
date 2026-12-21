"""Company master: add and edit companies (no delete; an inactive flag retires one)."""
from ..menu import register_program
from .routes import api_bp, web_bp

register_program(0, '00101', 'Add Company', '/master/company/add')
register_program(0, '00102', 'Edit Company', '/master/company/edit')

__all__ = ['api_bp', 'web_bp']
