# SPDX-License-Identifier: GPL-3.0-or-later
"""New references do not repeat one that is in use"""

from conftest import first_sheet

BREAKER = 'element_circuitbreaker'


def refs_of(runtime, code=BREAKER):
    project = runtime.get_session().project
    return [element.fields['ref']['value'] for element in project.all_elements() if element.code == code]


def insert(runtime, x, code=BREAKER, **fields):
    return runtime.call('drawing.insert', {'sheet': first_sheet(runtime), 'code': code, 'x': x, 'y': 80,
                                           'fields': fields or None})['value']['uids'][0]


def test_numbers_in_use_in_an_assembly_are_not_given_again(runtime):
    runtime.call('project.new')
    uids = [insert(runtime, 100*number) for number in range(1, 5)]
    runtime.call('drawing.assemble', {'uids': uids})
    runtime.call('drawing.renumber', {'mode': 'All'})
    assert refs_of(runtime) == ['A1-Q1', 'A1-Q2', 'A1-Q3', 'A1-Q4']
    # The first one keeps its number, the others are new
    for uid in uids[1:]:
        runtime.call('drawing.set_fields', {'uids': [uid], 'values': {'ref': 'Q?'}})
    runtime.call('drawing.renumber', {'mode': 'New elements only'})
    assert refs_of(runtime) == ['A1-Q1', 'A1-Q2', 'A1-Q3', 'A1-Q4']


def test_number_of_the_next_cross_reference(runtime):
    """Only references of the form CR1 count, not others that are made of the same letters"""
    runtime.call('project.new')
    for number, ref in enumerate(('CR2', 'RC7')):
        insert(runtime, 100*number, 'element_reference', ref=ref)
    assert runtime.get_session().project.get_reference_code() == 'CR3'
