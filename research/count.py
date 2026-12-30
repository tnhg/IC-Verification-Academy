"""Deduplicate the public discovery lists without treating a search hit as an admission."""
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent


def read(path):
    return json.loads(path.read_text('utf8'))


def counts():
    repos=set()
    for name in ('github.json','../labs/uvm/discovery.json','github-wave2.json'):
        index=read(HERE/name)
        hits={s.lower() for q in index.get('queries',index.get('results'))
              for s in q.get('results',q.get('names'))}
        assert len(hits)==index['unique']
        repos.update(hits)
        yield name,len(repos)
    ram = read(HERE/'../labs/peripheral/index.json')[0]['repo']
    repos.add(ram.split('github.com/')[1].lower())
    yield 'RAM',len(repos)
    repos.update(row['repo'].lower() for q in read(HERE/'round4/search.json') for row in q['rows'])
    yield 'arithmetic queries',len(repos)
    repos.update(s['repo'].lower().split('github.com/')[1] for s in read(HERE/'round4/snapshots.json'))
    yield 'arithmetic snapshots',len(repos)
    doc=(HERE/'round4/候选审查.md').read_text('utf8')
    names=re.findall(r'github.com/([^/]+/[^/]+)/tree/[0-9a-f]{40}',doc)
    assert len(names)==6
    repos.update(s.lower() for s in names)
    yield 'arbitration snapshots',len(repos)
    index = read(HERE/'round5/search.json')
    hits = {repo.lower() for q in index['results'] for repo in q['names']}
    assert len(hits) == index['unique']
    repos.update(hits)
    yield 'verification and stimulus queries',len(repos)
    protocols = read(HERE/'round5/protocol-search.json')
    hits = {repo.lower() for q in protocols['results'] for repo in q['names']}
    assert len(hits) == protocols['unique']
    repos.update(hits)
    repos.update(row['repo'].split('github.com/')[1].lower()
                 for row in read(HERE/'round5/protocol-snapshots.json')['github'])
    yield 'protocol queries and snapshots',len(repos)
    for folder in ('sequence','axigpio'):
        repos.update(x['repo'].split('github.com/')[1].lower() for x in read(HERE/f'../labs/{folder}/index.json'))
    yield 'wave 5 project sources',len(repos)
    for stream in ('uvm','traffic','stream'):
        listing = read(HERE/f'round6/{stream}-search.json')
        hits={name.lower() for q in listing.get('results',listing.get('queries')) for name in q['names']}
        assert len(hits)==listing.get('unique',91)
        repos.update(hits)
        yield stream+' wave 6 queries',len(repos)
    repos.update(x['repo'].lower() for x in read(HERE/'round6/traffic-snapshots.json'))
    repos.update(x['repo'].split('github.com/')[1].lower() for x in read(HERE/'round6/stream-snapshots.json')['github'])
    yield 'wave 6 snapshots',len(repos)
    for stream in ('uvm','coverage'):
        listing = read(HERE/f'round7/{stream}-search.json')
        hits={name.lower() for q in listing['results'] for name in q['names']}
        assert len(hits)==listing['unique']
        repos.update(hits)
        yield stream+' wave 7 queries',len(repos)
    listing = read(HERE/'round8/bus-search.json')
    hits={name.lower() for q in listing['results'] for name in q['names']}
    assert len(hits)==listing['unique']
    repos.update(hits)
    yield 'peripheral wave 8 queries',len(repos)
    listing = read(HERE/'round9/router-search.json')
    hits={name.lower() for q in listing['results'] for name in q['names']}
    assert len(hits)==listing['unique']
    repos.update(hits)
    yield 'packet router wave 9 queries',len(repos)
    listing = read(HERE/'round9/rle-search.json')
    hits={name.lower() for q in listing['results'] for name in q['names']}
    assert len(hits)==listing['unique']
    repos.update(hits)
    yield 'run-length wave 9 queries',len(repos)
    for group in ('router','rle'):
        snapshots=read(HERE/f'round9/{group}-snapshots.json')
        repos.update(row['repo'].split('github.com/')[1].lower() for row in snapshots['github'])
    yield 'wave 9 snapshots',len(repos)
    listing=read(HERE/'round10/power-search.json')
    hits={name.lower() for q in listing['results'] for name in q['names']}
    assert len(hits)==listing['unique']
    repos.update(hits)
    yield 'power wave 10 queries',len(repos)
    snapshots=read(HERE/'round10/power-snapshots.json')
    repos.update(row['repo'].split('github.com/')[1].lower() for row in snapshots['github'])
    yield 'wave 10 snapshots',len(repos)
    listing=read(HERE/'round11/fifo-search.json')
    hits={name.lower() for q in listing['results'] for name in q['names']}
    assert len(hits)==listing['unique']
    repos.update(hits)
    yield 'FIFO wave 11 queries',len(repos)
    snapshots=read(HERE/'round11/fifo-snapshots.json')
    repos.update(row['repo'].split('github.com/')[1].lower() for row in snapshots['github'])
    yield 'wave 11 snapshots',len(repos)
    listing=read(HERE/'round12/uartvote-search.json')
    hits={name.lower() for q in listing['results'] for name in q['names']}
    assert len(hits)==57
    repos.update(hits)
    yield 'wave 12 protocol queries',len(repos)
    snapshots=read(HERE/'round12/uartvote-snapshots.json')
    repos.update(row['repo'].split('github.com/')[1].lower() for row in snapshots['github'])
    yield 'wave 12 snapshots',len(repos)
    listing=read(HERE/'round13/manchester-search.json')
    hits={name.lower() for q in listing['results'] for name in q['names']}
    assert len(hits)==119
    repos.update(hits)
    yield 'wave 13 encoding queries',len(repos)
    snapshots=read(HERE/'round13/manchester-snapshots.json')
    repos.update(row['repo'].split('github.com/')[1].lower() for row in snapshots['github'])
    yield 'wave 13 snapshots',len(repos)
    listing=read(HERE/'round14/cachewb-search.json')
    hits={name.lower() for q in listing['results'] for name in q['names']}
    assert len(hits)==118
    repos.update(hits)
    yield 'wave 14 cache queries',len(repos)
    snapshots=read(HERE/'round14/cachewb-snapshots.json')
    repos.update(row['repo'].split('github.com/')[1].lower() for row in snapshots['github'])
    yield 'wave 14 snapshots',len(repos)
    listing=read(HERE/'round15/vending-search.json')
    hits={name.lower() for q in listing['results'] for name in q['names']}
    assert len(hits)==102
    repos.update(hits)
    yield 'wave 15 vending queries',len(repos)
    snapshots=read(HERE/'round15/vending-snapshots.json')
    repos.update(row['repo'].split('github.com/')[1].lower() for row in snapshots['github'])
    yield 'wave 15 snapshots',len(repos)
    listing=read(HERE/'round16/apbscore-search.json')
    hits={name.lower() for q in listing['results'] for name in q['names']}
    assert len(hits)==144
    repos.update(hits)
    yield 'wave 16 scoreboard queries',len(repos)
    snapshots=read(HERE/'round16/apbscore-snapshots.json')
    repos.update(row['repo'].split('github.com/')[1].lower() for row in snapshots['github'])
    yield 'wave 16 snapshots',len(repos)
    listing=read(HERE/'round18/credit-search.json')
    hits={name.lower() for q in listing['results'] for name in q['names']}
    assert len(hits)==224
    repos.update(hits)
    yield 'wave 18 credit queries',len(repos)
    snapshots=read(HERE/'round18/credit-snapshots.json')
    repos.update(row['repo'].split('github.com/')[1].lower() for row in snapshots['github'])
    yield 'wave 18 snapshots',len(repos)
    listing=read(HERE/'round19/cdcbus-search.json')
    hits={name.lower() for q in listing['results'] for name in q['names']}
    assert len(hits)==141
    repos.update(hits)
    yield 'wave 19 cdcbus queries',len(repos)
    snapshots=read(HERE/'round19/cdcbus-snapshots.json')
    repos.update(row['repo'].split('github.com/')[1].lower() for row in snapshots['github'])
    yield 'wave 19 snapshots',len(repos)
    listing=read(HERE/'round20/mesi-search.json')
    hits={name.lower() for q in listing['results'] for name in q['names']}
    assert len(hits)==111
    repos.update(hits)
    yield 'wave 20 mesi queries',len(repos)
    snapshots=read(HERE/'round20/mesi-snapshots.json')
    repos.update(row['repo'].split('github.com/')[1].lower() for row in snapshots['github'])
    yield 'wave 20 snapshots',len(repos)
    listing=read(HERE/'round21/memuvm-search.json')
    hits={name.lower() for q in listing['results'] for name in q['names']}
    assert len(hits)==289
    repos.update(hits)
    yield 'wave 21 memuvm queries',len(repos)
    snapshots=read(HERE/'round21/memuvm-snapshots.json')
    repos.update(row['repo'].split('github.com/')[1].lower() for row in snapshots['github'])
    yield 'wave 21 snapshots',len(repos)
    listing=read(HERE/'round22/banks-search.json')
    hits={name.lower() for q in listing['results'] for name in q['names']}
    assert len(hits)==327
    repos.update(hits)
    yield 'wave 22 banks queries',len(repos)
    snapshots=read(HERE/'round22/banks-snapshots.json')
    repos.update(row['repo'].split('github.com/')[1].lower() for row in snapshots['github'])
    yield 'wave 22 snapshots',len(repos)
    listing=read(HERE/'round23/vga-search.json')
    hits={name.lower() for q in listing['results'] for name in q['names']}
    assert len(hits)==352
    repos.update(hits)
    yield 'wave 23 vga queries',len(repos)
    snapshots=read(HERE/'round23/vga-snapshots.json')
    repos.update(row['repo'].split('github.com/')[1].lower() for row in snapshots['github'])
    yield 'wave 23 snapshots',len(repos)
    listing=read(HERE/'round24/secded-search.json')
    hits={name.lower() for q in listing['results'] for name in q['names']}
    assert len(hits)==245
    repos.update(hits)
    yield 'wave 24 secded queries',len(repos)
    snapshots=read(HERE/'round24/secded-snapshots.json')
    repos.update(row['repo'].split('github.com/')[1].lower() for row in snapshots['github'])
    repos.update(row['repo'].split('github.com/')[1].lower() for row in read(HERE/'round24/secded-trees.json'))
    yield 'wave 24 snapshots and tree inspections',len(repos)
    for key,expected in [('i2s',312),('nec',319)]:
        listing=read(HERE/f'round26/{key}-search.json')
        hits={name.lower() for q in listing['results'] for name in q['names']}
        assert len(hits)==expected
        repos.update(hits)
        yield f'wave 26 {key} queries',len(repos)
        repos.update(row['repo'].split('github.com/')[1].lower() for row in read(HERE/f'round26/{key}-trees.json'))
        if key=='nec':
            snapshots=read(HERE/'round26/nec-snapshots.json')
            repos.update(row['repo'].split('github.com/')[1].lower() for row in snapshots['github'])
        yield f'wave 26 {key} evidence',len(repos)
    listing=read(HERE/'round27/spislave-search.json')
    hits={name.lower() for q in listing['results'] for name in q['names']}
    assert len(hits)==361
    repos.update(hits)
    yield 'wave 27 peripheral queries',len(repos)
    for listing in (read(HERE/'round27/spislave-trees.json'),read(HERE/'round27/spislave-snapshots.json')['github']):
        repos.update(row['repo'].split('github.com/')[1].lower() for row in listing)
    yield 'wave 27 peripheral evidence',len(repos)
    # These projects were already present but are absent from the stored search lists.
    direct={'alexforencich/verilog-i2c','alexforencich/verilog-lfsr','alexforencich/verilog-wishbone',
            'josedg45/pwm-verilog','nandland/spi-master'}
    assert not repos.intersection(direct)
    yield 'wave 27 including separately sourced projects',len(repos|direct)
    repos.update(direct)
    listing=read(HERE/'round28/apbsram-search.json')
    hits={name.lower() for q in listing['results'] for name in q['names']}
    assert len(hits)==574 and len(hits-repos)==439
    trees=read(HERE/'round28/apbsram-trees.json')
    inspected={r['repo'].split('github.com/')[1].lower() for r in trees}
    assert len(inspected)==len(trees)==54 and inspected<=hits-repos
    repos.update(hits)
    yield 'wave 28 APB and bus queries including separately sourced projects',len(repos)
    listing=read(HERE/'round29/fir4-search.json')
    hits={name.lower() for q in listing['results'] for name in q['names']}
    assert len(hits)==500 and len(hits-repos)==478
    trees=read(HERE/'round29/fir4-trees.json')
    snapshots=read(HERE/'round29/fir4-snapshots.json')['github']
    assert len(trees)==21 and len(snapshots)==5
    for item in trees+snapshots:
        assert item['repo'].split('github.com/')[1].lower() in hits
    repos.update(hits)
    yield 'wave 29 DSP including separately sourced projects',len(repos)
    queries=read(HERE/'round30/uvmscout-search.json')['results']
    assert len(queries)==26 and sum(len(q['names']) for q in queries)==949
    pairs={(name.lower(),i) for q in queries for name,i in zip(q['names'],q['ids'])}
    hits={name for name,i in pairs}
    assert len(hits)==len(pairs)==len({i for name,i in pairs})==515 and len(hits-repos)==247
    repos.update(hits)
    yield 'wave 30 UVM including separately sourced projects',len(repos)


if __name__=='__main__':
    for name,num in counts():
        print(name,num)
