#!/usr/bin/env python3
"""Build the deterministic reservation fixture artifact without AWS access."""
import build_fixture_package as package

package.SOURCES = tuple(sorted((*package.SOURCES, 'experimental_repository_reservation.py')))

if __name__ == '__main__':
    package.main()
