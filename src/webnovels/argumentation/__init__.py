"""Dung's Abstract Argumentation Framework (AF) + xAIF JSON exporter for diegetic compossibility conflicts."""

from webnovels.argumentation.dung import (
    ArgumentationFramework,
    AttackRelation,
    EdgeArgument,
    build_compossibility_attacks,
)

__all__ = [
    "EdgeArgument",
    "AttackRelation",
    "ArgumentationFramework",
    "build_compossibility_attacks",
]
