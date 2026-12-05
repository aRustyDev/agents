set shell := ["sh", "-eu", "-c"]

mod corpus 'maintainers/corpus.justfile'
mod skill 'maintainers/skill.justfile'

default:
    @just --list --list-submodules
