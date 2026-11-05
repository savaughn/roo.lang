"""Local combined-pack export using the matching disc and message adapter."""
from pathlib import Path

from eng_fmap import combine_replacements, parse_pack
from game_import import folder_files, image_choices, unpack_archive
from saturn_disc import Disc
from text_rebuild import rebuild_sources


def export_game_text(pack, sources, source_path, cache):
    source = Path(source_path).expanduser().resolve()
    if not source.exists():
        raise ValueError('Game source is unavailable. Import the matching game image again before exporting text.')
    if source.suffix.lower() == '.zip':
        source = unpack_archive(source, Path(cache).resolve(), lambda _: None)
    if source.is_dir():
        choices = image_choices(folder_files(source))
        if len(choices) != 1:
            raise ValueError('Text export needs one matching disc image. Import its CUE or ISO directly.')
        source = choices[0]
    with Disc(source) as disc:
        sections = parse_pack(pack)[1]
        marker = sections.get(b'RVWF')
        proportional = marker in (b'GS-9018 V1.007 RVW1', b'GS-9018 V1.007 RVW2')
        replacements, files = rebuild_sources(disc, sources, proportional=proportional,
                                             word_wrap=marker == b'GS-9018 V1.007 RVW2')
        if not replacements:
            raise ValueError('No changed game-text sectors to export.')
        combined = combine_replacements(pack, replacements, disc)
    return combined, {'files': files, 'sectors': len(replacements),
                      'translatedRows': sum(f['translatedRows'] for f in files),
                      'longRows': sum(len(f['longRows']) for f in files)}
