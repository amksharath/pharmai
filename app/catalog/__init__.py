"""Catalog masters: Company (principal) > Division > Product."""
from ..menu import register_program
from .models import seed_taxes
from .routes import MASTERS, api_bp, web_bp

register_program(0, '00004', 'Company (Principal)', '/master/principal')
register_program(0, '00011', 'Division', '/master/division')
register_program(0, '00005', 'Tax', '/master/tax')
register_program(0, '00006', 'Product', '/master/product')
register_program(0, '00012', 'Molecule', '/master/molecule')

__all__ = ['api_bp', 'web_bp', 'MASTERS', 'seed_taxes']
