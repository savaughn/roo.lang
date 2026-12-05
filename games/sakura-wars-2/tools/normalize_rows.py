#!/usr/bin/env python3
"""Normalize merged draft/review rows to the project conventions.

Applies, in order, to every English row of the given banks:
  * speaker full names -> short names;
  * canonical English for known item/proper-noun originals (CANON);
  * for rows still 'agent-draft', reuse of already-reviewed English for an
    identical original in the --reuse-from banks (same Japanese -> same English);
  * spelling fixes for proper nouns the drafters guess (SUBS);
  * honorific rule: only "Ogami-san" survives (also for Kohran's 大神はん);
    other -san/-kun/-chan/-han go;
  * note hygiene: leaked tracebacks become "UNCERTAIN: speaker inferred";
  * with --promote, rows still 'agent-draft' become 'agent-reviewed-unchanged'.
A substitution that would no longer fit the 28x3 box is skipped and
counted. The last record of each bank (punctuation sample) is left alone.
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_bank  # noqa: E402

NAMES = {'Ogami Ichiro': 'Ogami', 'Shinguji Sakura': 'Sakura', 'Yoneda Ikki': 'Yoneda', 'General Yoneda': 'Yoneda',
         'Soletta Orihime': 'Orihime', 'Kanzaki Sumire': 'Sumire', 'Maria Tachibana': 'Maria', 'Tachibana Maria': 'Maria',
         'Kirishima Kanna': 'Kanna', 'Li Kohran': 'Kohran', 'Ri Kohran': 'Kohran', 'Fujieda Kaede': 'Kaede',
         'Reni Milchstrasse': 'Reni', 'Kayama Yuichi': 'Kayama', 'Narration': 'Ogami', 'Narrator': 'Ogami', 'Oni King': 'Kiou', 'Demon King': 'Kiou', 'Ren': 'Reni', 'Hanagumi member': 'Flower Division member'}
CANON = {
    '魔神器の一つ、珠。\n無頼組から託された。': 'One of the Majinki: the Jewel. Entrusted by the Burai-gumi.',
    '霊剣荒鷹。\n真宮寺家に伝わる秘剣。': 'Spirit sword Arataka. A secret sword of the Shinguji family.',
    '神剣白羽鳥。\nかえでから託された\n藤枝家に伝わる秘剣。': 'Divine sword Shirahatori. A Fujieda family secret sword, entrusted by Kaede.',
    '光刀無形。\n山崎真之介が元の所有者。\n一馬から託された秘刀。': 'Koutou Mukei. Once owned by Yamazaki Shinnosuke. Entrusted by Kazuma.',
    '神刀滅却。\n米田から託された秘刀。': 'Shintou Mekkyaku. A secret sword entrusted by Yoneda.',
    '魔神器の一つ、剣。\n鬼王から取り戻した。': 'One of the Majinki: the Sword. Recovered from Kiou.',
    '魔神器の一つ、鏡。\n鬼王から取り戻した。': 'One of the Majinki: the Mirror. Recovered from Kiou.',
}
SUBS = [(r'\bKouran\b|\bKoran\b|\bKoh-ran\b', 'Kohran'), (r'\bRen\b(?!-)|\bRei\b(?!-)', 'Reni'), (r'\bGochisousama\b', 'Thanks for the meal'), (r'Eisenkreit|Eisenkreid|Eisenklite|Eisen Kleid|Eisen Crite|Eisencrite|Eisenkrite|Eisen Kreit', 'Eisenkleid'),
        (r'\bKioh\b|\bKi-?oh\b|the Oni King|Oni King', 'Kiou'), (r'\bMashinki\b|\bMajin-ki\b|Magic God Artifacts?', 'Majinki'),
        (r'Muraigumi|Burai Gumi|Burai gumi|Buraigumi', 'Burai-gumi'), (r'Mashou Kihei|Masou-kihei|Masoukihei', 'Masou Kihei'),
        (r'Sho+gei-?maru|Shokei-?maru', 'Shougei-maru'), (r'Kouto Mukei|Kotou Mukei|Koto Mukei', 'Koutou Mukei'),
        (r'Shinto Metsukyaku|Shintou Metsukyaku|Shinto Mekkyaku', 'Shintou Mekkyaku'), (r'Teito Nippo|Teito Daily', 'Capital Daily'),
        (r'Hakuucho|Hakuchou|Shirahadori', 'Shirahatori'), (r'Mr\. Ogami', 'Ogami-san'),
        (r'Onii-chan|onii-chan|Oniichan', 'Big Brother'), (r'\b[Bb]ig [Bb]rother\b', 'Big Brother'),
        (r'Gorai-?go|Gourai-?gou', 'Gourai-go')]


def normalize_text(t, original, speaker):
    t = re.sub(r"(\b[A-Z][a-z]+)-(kun|chan|han)\b", r'\1', t)
    t = re.sub(r"\b(?!Ogami)([A-Z][a-z]+)-san\b", r'\1', t)
    for a, z in SUBS:
        t = re.sub(a, z, t)
    if ('大神さん' in original or '大神はん' in original) and speaker != 'Ogami' and 'Ogami' in t and 'Ogami-san' not in t:
        t = re.sub(r'\bOgami\b(?!-)', 'Ogami-san', t)
    return t


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--text-dir', type=Path, default=Path('games/sakura-wars-2/text'))
    ap.add_argument('--reuse-from', nargs='*', default=[], help='reviewed banks whose English is reused for identical originals')
    ap.add_argument('--promote', action='store_true', help="agent-draft -> agent-reviewed-unchanged (after a review merge)")
    ap.add_argument('banks', nargs='+')
    args = ap.parse_args()
    ref = {}
    for b in args.reuse_from:
        for r in json.loads((args.text_dir / f'{b}.json').read_text())['rows']:
            if r.get('text') and r.get('translationStatus') != 'left-original' and len(r['original']) > 6:
                ref.setdefault(r['original'], r['text'])
    for b in args.banks:
        p = args.text_dir / f'{b}.json'
        d = json.loads(p.read_text())
        rows = d['rows']
        lastrec = max(r['record'] for r in rows)
        n = {'canon': 0, 'reused': 0, 'subs': 0, 'unfit': 0}
        st = {}
        for r in rows:
            if r.get('speaker') in NAMES:
                r['speaker'] = NAMES[r['speaker']]
            note = r.get('note') or ''
            if 'Traceback' in note or 'Error:' in note:
                r['note'] = 'UNCERTAIN: speaker inferred'
            if args.promote and r.get('translationStatus') == 'agent-draft':
                r['translationStatus'] = 'agent-reviewed-unchanged'
            if r.get('text') and r['record'] != lastrec:
                if r['original'] in CANON:
                    if r['text'] != CANON[r['original']]:
                        r['text'] = CANON[r['original']]
                        n['canon'] += 1
                elif r.get('translationStatus') == 'agent-draft' and r['original'] in ref and ref[r['original']] != r['text']:
                    r['text'] = ref[r['original']]
                    n['reused'] += 1
                else:
                    t = normalize_text(r['text'], r['original'], r.get('speaker'))
                    if t != r['text']:
                        try:
                            build_bank.wrap_english(t)
                            r['text'] = t
                            n['subs'] += 1
                        except build_bank.Unfit:
                            n['unfit'] += 1
                build_bank.wrap_english(r['text'])
            st[r.get('translationStatus')] = st.get(r.get('translationStatus'), 0) + 1
        p.write_text(json.dumps(d, ensure_ascii=False, indent=1) + '\n')
        eng = sum(1 for r in rows if r.get('text'))
        unc = sum(1 for r in rows if 'UNCERTAIN' in (r.get('note') or ''))
        print(b, len(rows), 'rows', eng, 'english', n, 'uncertain', unc, st,
              'speakers', sorted({r.get('speaker') for r in rows if r.get('speaker')}))


if __name__ == '__main__':
    main()
