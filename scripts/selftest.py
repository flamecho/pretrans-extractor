"""Synthetic reading-export quality regression fixtures. Run with an isolated temporary root; no game data is used."""
import argparse
import contextlib
import io
import os
import shutil
import sys
import tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from check_text import check
BOM = b'\xef\xbb\xbf'
CLEAN = 'きょうはいい天気ですね。\n「そうですね。」\n'

def case(name, text, e=(), w=(), not_e=(), not_w=(), names=(), bom=True, nl='\n', note='', kw=None, charset=None, no_charset=False):
    body = text.replace('\n', nl)
    return dict(name=name, data=(BOM if bom else b'') + body.encode('utf-8'), e=list(e), w=list(w), not_e=list(not_e), not_w=list(not_w), names=list(names), note=note, kw=dict(kw or {}), charset=charset, no_charset=no_charset)
CASES = [case('干净样本', CLEAN, note='规范产物不应有任何 E/W'), case('无 BOM', CLEAN, e=['BOM 缺失'], bom=False), case('CRLF', CLEAN, e=['出现 CR'], nl='\r\n'), case('半角假名', 'これはｱｲｳです。\n', e=['半角假名'], note='最高频漏检之一：cp932 首字节损坏'), case('半角标点', 'テスト｡です。\n', w=['半角标点'], e=[], note='U+FF61-65 是原文用字，只能 W'), case('私用区PUA', 'テスト\ue000です。\n', e=['私用区 PUA']), case('解码失败', 'テスト�です。\n', e=['U+FFFD']), case('占位符〓', 'テスト〓です。\n', e=['`〓` 占位符']), case('控制符', 'テスト\x01です。\n', e=['控制符(C0)']), case('引号不配对', 'これは「テストです。\n', w=['引号不配对'], note='失衡为来源待查探针，不自动配平'), case('行首孤立标点', '、これはテストです。\n', w=['行首孤立标点']), case('颜文字单侧括号', 'テスト（￣Д￣；です。\n', not_w=['引号不配对'], note='颜文本就单侧括号，不得误报'), case('独立名札行', '【甲】\n【甲】\n', e=['独立名字札行']), case('行首【名】+正文', '【甲】「おはよう」\n【甲】「おはよう」\n', e=['行首【名】＋正文']), case('行首名前冒号', '甲：おはよう\n甲：おはよう\n', e=['行首「名前：」']), case('字段标签放行', '送信者：乙\n送信者：乙\n', not_e=['行首「名前：」'], note='邮件表/书信的字段名是正文'), case('特效括号放行', '【カラダ……】\n【カラダ……】\n', not_e=['独立名字札行'], note='含句读的【】是上屏特效，非名札'), case('句号缺失', 'テスト、ああ\n' * 320, w=['全篇 0 个句号'], note='句号统计仅定位可能的解码问题'), case('插入宏残留', 'テスト@GameLastです。\n', e=['未解析插入宏']), case('主角名缺失', CLEAN, w=['主角名'], names=['甲']), case('主角名命中', CLEAN + '甲はここにいる。\n', not_e=[], w=[], names=['甲']), case('双版-声明且结构相符', 'きょうはいい天気ですね。\nはい、そうですね。\nきょうはいい天気ですね。はい、そうですね。\nあしたも晴れるといいですね。\nええ、そう思いますよ。\nあしたも晴れるといいですね。ええ、そう思いますよ。\nそれはよかった。\nほんとうに。\nそれはよかった。ほんとうに。\n', kw={'dual': True}, not_e=['未检出足够的合并行', '未加 `--dual`'], note='三条合并行＋--dual ⇒ 版式一致，不应报版式类 E'), case('双版-声明但无合并行', CLEAN, w=['未检出紧邻拼接候选'], kw={'dual': True}, note='没有来源映射时仅警告，不能按拼接统计判版式'), case('双版-检出但未声明', 'きょうはいい天気ですね。\nはい、そうですね。\nきょうはいい天気ですね。はい、そうですね。\nあしたも晴れるといいですね。\nええ、そう思いますよ。\nあしたも晴れるといいですね。ええ、そう思いますよ。\nそれはよかった。\nほんとうに。\nそれはよかった。ほんとうに。\n', w=['紧邻拼接候选'], note='巧合同文不自动改判双版，只提供候选'), case('台账-缺失', CLEAN, e=['台账缺失'], no_charset=True, note='未生成台账 ⇒ E（先人工核对再 --init-charset）'), case('台账-已备案', 'この記号☆は原文どおりです。\n', charset='# t\n☆\t1\n', not_e=['未备案的非日文字符'], note='☆ 已在台账里 ⇒ 不应报未备案'), case('台账-未备案', 'この記号☆と★が混在。\n', charset='# t\n☆\t1\n', e=['未备案的非日文字符'], note='★ 不在台账 ⇒ E（新出现的符号必须人工过一遍）'), case('台账-init 生成', CLEAN, kw={'init_charset': True}, no_charset=True, not_e=['台账缺失'], note='--init-charset 应先生成再判，不应报缺失')]

def split_msgs(out):
    e = [l[6:] for l in out.split('\n') if l.startswith('  [E] ')]
    w = [l[6:] for l in out.split('\n') if l.startswith('  [W] ')]
    return (e, w)
CJK = lambda ch: 12352 <= ord(ch) <= 12543 or 13312 <= ord(ch) <= 19903 or 19968 <= ord(ch) <= 40959 or (12288 <= ord(ch) <= 12351) or (65281 <= ord(ch) <= 65376) or (65504 <= ord(ch) <= 65518)

def run(c, verbose):
    d = tempfile.mkdtemp(prefix='selftest_')
    outdir = os.path.join(d, 'out')
    os.makedirs(outdir, exist_ok=True)
    p = os.path.join(outdir, 'sample.txt')
    try:
        with open(p, 'wb') as f:
            f.write(c['data'])
        if not c['no_charset']:
            allow_dir = os.path.join(d, '解析报告', 'allow')
            os.makedirs(allow_dir, exist_ok=True)
            if c['charset'] is not None:
                body = c['charset']
            else:
                chars = sorted({ch for ch in c['data'].decode('utf-8', 'replace') if ch not in '\n\r' and (not CJK(ch)) and (ch != '\ufeff')})
                body = '# 自动登记（selftest 基线）\n' + ''.join((ch + '\t1\n' for ch in chars))
            with io.open(os.path.join(allow_dir, 'sample.charset'), 'w', encoding='utf-8', newline='\n') as charset_file:
                charset_file.write(body)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            passed = check(p, c['names'], 200.0, True, **c['kw'])
        out = buf.getvalue()
    finally:
        shutil.rmtree(d, ignore_errors=True)
    E, W = split_msgs(out)
    bad = []
    if bool(E) != bool(c['e']) or passed != (not E):
        bad.append('ERROR 集合或返回值与预期不符')
    for message in E:
        if not any((expected in message for expected in c['e'])):
            bad.append('未预期 [E] %r' % message)
    for s in c['e']:
        if not any((s in x for x in E)):
            bad.append('应有 [E] %r' % s)
    for s in c['w']:
        if not any((s in x for x in W)):
            bad.append('应有 [W] %r' % s)
    for s in c['not_e']:
        if any((s in x for x in E)):
            bad.append('不应有 [E] %r' % s)
    for s in c['not_w']:
        if any((s in x for x in W)):
            bad.append('不应有 [W] %r' % s)
    if verbose or bad:
        print('  %s [E] %s' % (c['name'], E or '—'))
        print('  %s [W] %s' % (c['name'], W or '—'))
    return bad

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('-v', '--verbose', action='store_true')
    ap.add_argument('filter', nargs='?', default='')
    a = ap.parse_args()
    picked = [c for c in CASES if a.filter in c['name']]
    if not picked:
        sys.exit('没有匹配 %r 的用例' % a.filter)
    fails = 0
    for c in picked:
        bad = run(c, a.verbose)
        mark = 'FAIL' if bad else ' ok '
        print('[%s] %s%s' % (mark, c['name'], '  ← ' + c['note'] if c['note'] and bad else ''))
        for b in bad:
            print('       %s' % b)
        fails += 1 if bad else 0
    print('\n--- 用例 %d ｜ 通过 %d ｜ 失败 %d ---' % (len(picked), len(picked) - fails, fails))
    return 1 if fails else 0
if __name__ == '__main__':
    sys.exit(main())
