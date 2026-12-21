"""Accounts masters. Group Ac is built; Ledger Ac and Bank follow."""
from ..menu import register_program
from .models import AccountGroup, seed_groups

register_program(0, '00007', 'Group Ac', '/master/group')

__all__ = ['AccountGroup', 'seed_groups']
