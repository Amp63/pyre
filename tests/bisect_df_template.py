"""
Finds which blocks make DF refuse a template: places every block of a corpus template as its own
one-block function, scans, and reports the blocks DF didn't place.

Usage (from the pyre repo root, in code mode on the test plot):
    python tests/bisect_df_template.py "gen set_var 10"
"""

import sys
from pathlib import Path

import dfpyre
from dfpyre import Function
from dfpyre.core.codeblock import CodeBlock

sys.path.insert(0, str(Path(dfpyre.__file__).resolve().parent.parent / 'tests'))
from codeclient import CodeClientSession  # noqa: E402
from helpers import decode, starter_key  # noqa: E402
from test_df_recordings import ALL_TEMPLATES  # noqa: E402


def main():
    name = sys.argv[1] if len(sys.argv) > 1 else 'gen set_var 10'
    _, make_template = ALL_TEMPLATES[name]
    codeblocks = make_template().codeblocks[1:]  # Skip the function block

    # One function per block (conditionals/repeats would need their brackets, but set_var blocks are standalone)
    singles: dict[str, tuple[CodeBlock, str]] = {}
    for i, block in enumerate(codeblocks, start=1):
        if block.type == 'bracket':
            continue
        template = Function(f'bisect {i:02d}', codeblocks=[block])
        singles[starter_key(decode(template))] = (block, template.build())

    with CodeClientSession() as cc:
        cc.authorize()
        cc.ensure_code_mode()
        print(f'Placing {len(singles)} one-block templates from "{name}"...')
        cc.place([code for _, code in singles.values()], mode='swap', timeout=60)
        scanned = {starter_key(t) for t in cc.scan()}

    refused = [(key, block) for key, (block, _) in singles.items() if key not in scanned]
    print(f'\nPlaced {len(singles) - len(refused)} of {len(singles)}.')
    for key, block in refused:
        print(f'  REFUSED {key}: {block.type} {block.action_name!r} tags={block.tags}')
    if not refused:
        print('Every block placed on its own, so the problem is a combination (or the template as a whole).')


if __name__ == '__main__':
    main()
