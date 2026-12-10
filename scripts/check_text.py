"""Validate the reading-text export preset (UTF-8 BOM/LF, character ledger, declarations and optional page map). This is not a patch-record validator or proof of native display coverage."""
import argparse
import collections
import json
import io
import re
import sys
import os
from pathlib import Path
import unicodedata
from _lib.safeio import preflight_targets, write_new
C0_BAD = re.compile('[\\x00-\\x08\\x0b\\x0c\\x0e-\\x1f\\x7f]')
HALFWIDTH_KANA = re.compile('[\\uFF66-\\uFF9F]')
HALFWIDTH_PUNCT = re.compile('[\\uFF61-\\uFF65]')
PUA = re.compile('[\\uE000-\\uF8FF]')
FFFD = '�'
GETA = '〓'
_NAME_INNER = '[^】。、…‥]{1,20}'
NAME_PLATE = re.compile('^[!！]?【' + _NAME_INNER + '】$')
NAME_PREFIX_BRACKET = re.compile('^[!！]?【' + _NAME_INNER + '】')
NAME_PREFIX_BRACKET_OK = re.compile('^[!！]?【[^】]*[・＠][^】]*】')
NAME_PREFIX_COLON = re.compile('^[^\\s。「、！？…‥（(【『」』）)〔〕［］《》〈〉—―‐−─～〜Ａ-Ｚａ-ｚ０-９]{1,8}[：:]')
ALLOWED_SYM = set('\u3000、。・…‥—―‐−─～〜「」『』（）()［］[]｛｝{}〈〉《》【】〔〕！？!?，,．.：:；;／/＼＊*＃#＠@＆&％%＋+＝=＜＞＄￥￥￠￡№♪☆★○●◎◇◆□■△▲▽▼※→←↑↓〒〆々〻ヽヾゝゞ０１２３４５６７８９')

def disp_width(s: str) -> float:
    w = 0.0
    for ch in s:
        w += 1.0 if unicodedata.east_asian_width(ch) in ('W', 'F') else 0.5
    return w

def is_jp(ch: str) -> bool:
    o = ord(ch)
    for a, b in ((12288, 12543), (19968, 40959), (65281, 65376), (8208, 8251), (8592, 8703), (9312, 9471), (9472, 9727)):
        if a <= o <= b:
            return True
    return o in (256, 215, 247)

def report_format(report_text):
    modes = set()
    for line in report_text.splitlines():
        line = line.replace('**', '')
        field = re.match('^\\s*(?:[-*]\\s+)?版式\\s*[：:]\\s*(.*)$', line)
        if not field:
            continue
        value = re.match('^(双版对照|单版|単版)(?=$|[\\s（(；;，,。])', field.group(1).strip())
        if not value:
            raise ValueError('版式字段须为单版或双版对照')
        modes.add('dual' if value.group(1) == '双版对照' else 'single')
    if len(modes) > 1:
        raise ValueError('报告有相互冲突的版式声明')
    return next(iter(modes), None)

def merged_candidates(lines):
    count = 0
    for i, current in enumerate(lines):
        remaining, parts = (len(current), 0)
        for j in range(i - 1, -1, -1):
            part = lines[j]
            if not part or len(part) > remaining or (not current.endswith(part, 0, remaining)):
                break
            remaining -= len(part)
            parts += 1
            if remaining == 0:
                if parts >= 2:
                    count += 1
                break
    return count

def validate_layout(path, lines, dual=False, expect_dual=False):
    errors = []
    try:
        with open(path, encoding='utf-8-sig') as f:
            mapping = json.load(f)
        if not isinstance(mapping, dict) or not isinstance(mapping.get('pages'), list):
            raise ValueError('需要对象及 pages 数组')
        pages = mapping['pages']
    except (OSError, ValueError) as exc:
        return (0, ['页映射无法读取：%s' % exc])
    if pages and (not dual):
        errors.append('单版声明与页映射中的多段合并页冲突')
    if expect_dual and (not pages):
        errors.append('`--expect-dual`：页映射没有多段合并页')
    used = set()
    for number, page in enumerate(pages, 1):
        label = '页映射 #%d' % number
        if not isinstance(page, dict):
            errors.append(label + ' 需要对象')
            continue
        segments, merged = (page.get('segments'), page.get('merged'))
        if not isinstance(segments, list) or len(segments) < 2 or any((type(n) is not int for n in segments)) or (type(merged) is not int):
            errors.append(label + ' 需要至少两条段行及整数合并行号')
            continue
        indices = segments + [merged]
        if any((n < 1 or n > len(lines) for n in indices)):
            errors.append(label + ' 行号越界或产物缺行')
            continue
        if indices != list(range(segments[0], merged + 1)):
            errors.append(label + ' 段行须连续且紧接合并行')
            continue
        if used.intersection(indices):
            errors.append(label + ' 重复使用其他页的输出行')
            continue
        used.update(indices)
        expected = page.get('merged_text', ''.join((lines[n - 1] for n in segments)))
        if not isinstance(expected, str):
            errors.append(label + ' merged_text 须为字符串')
        elif lines[merged - 1] != expected:
            errors.append(label + ' 合并行与来源段/完整页文本不符')
    return (len(pages), errors)

def check(path: str, names, maxlen: float, quiet: bool, allow=(), inline_name=False, dual=False, expect_dual=False, report=None, engine=None, init_charset=False, layout_map=None):
    engine = engine or {}
    raw = Path(path).read_bytes()
    text = raw.decode('utf-8-sig', 'replace')
    lines = text.split('\n')
    if lines and lines[-1] == '':
        lines.pop()
    err, warn = ([], [])
    ALLOW = {l.rstrip('\r') for l in allow}
    ENGINE = dict(engine or {})
    _cjk = sum((1 for ch in text if '\u3040' <= ch <= 'ヿ' or '一' <= ch <= '鿿'))
    is_en = len(text) > 0 and _cjk < len(text) * 0.01
    if not raw.startswith(b'\xef\xbb\xbf'):
        err.append('BOM 缺失（应为 UTF-8 with BOM）')
    ncr = raw.count(b'\r')
    if ncr:
        err.append('出现 CR ×%d（必须纯 LF）' % ncr)
    for label, pat, sep in (('U+FFFD（解码失败）', None, FFFD), ('`〓` 占位符', None, GETA)):
        if sep is GETA:
            c = sum((l.count(sep) for l in lines if l not in ALLOW))
        else:
            c = text.count(sep)
        if c:
            err.append('%s ×%d' % (label, c))
    c = len(C0_BAD.findall(text))
    if c:
        err.append('控制符(C0) ×%d' % c)
    hw_lines = [l for l in lines if HALFWIDTH_KANA.search(l) and l not in ALLOW]
    if hw_lines:
        err.append('半角假名 ×%d（疑「首字节损坏」化け）: %s' % (sum((len(HALFWIDTH_KANA.findall(l)) for l in hw_lines)), hw_lines[0][:30]))
    c = len(HALFWIDTH_PUNCT.findall(text))
    if c:
        warn.append('半角标点(U+FF61-65) ×%d（可能是原文用字，须人工核实；见 00b）' % c)
    c = len(PUA.findall(text))
    if c:
        err.append('私用区 PUA ×%d（未映射字形槽）' % c)
    KAOMOJI = set('￣￢ω∀∀дДσΣ＾´｀ﾟ▽△ヮ⌒')
    quote_text = '\n'.join((l for l in lines if not KAOMOJI & set(l) and l not in ALLOW))
    for a, b in (('「', '」'), ('『', '』'), ('（', '）'), ('(', ')')):
        ca, cb = (quote_text.count(a), quote_text.count(b))
        if ca != cb:
            warn.append('引号不配对 %s=%d / %s=%d%s（结构探针，修复须有源码依据）' % (a, ca, b, cb, '（双版对照：段行可半闭，合并行闭合；差 %+d 需归因）' % (cb - ca) if dual else ''))
    openq = [l for l in lines if l.startswith('「') and l.count('「') > l.count('」') and (l not in ALLOW)]
    if openq:
        warn.append('行首「未闭合 ×%d%s: %s' % (len(openq), '（双版对照：段行预期）' if dual else '（按源点击/页界核对）', ' | '.join((l[:30] for l in openq[:3]))))
    RESIDUE = [(re.compile('^[a-z][a-z0-9]*_[a-z0-9_]+$'), '资源/分支标签'), (re.compile(':[A-Za-z_][A-Za-z0-9_]*(?:\\s[^:」』]*)?:'), '内联控制码'), (re.compile('^\\s*(?:if|goto|gosub|resume|lsp|csp|mov|textclear)\\b.*$'), '脚本代码'), (re.compile('[A-Za-z0-9_]+/[A-Za-z0-9_.]+\\.(?:png|bmp|jpg|gif|wav|ogg|mp3)', re.I), '资源路径'), (re.compile('^\\s*[A-Za-z_]\\w*\\s+\\d[\\d,]*\\s*$'), '命令+参数'), (re.compile('\\|[A-Za-z0-9]{1,10}/[A-Za-z0-9_]{1,24}\\.?'), '目录号+资源码'), (re.compile('^[A-Z][A-Z0-9]*_[A-Z0-9_]+$'), '大写资源代号')]
    res = [(l, k) for l in lines if l not in ALLOW for rgx, k in RESIDUE if rgx.search(l)]
    if res:
        byk = {}
        for l, k in res:
            byk.setdefault(k, []).append(l)
        err.append('脚本/资源残留 ×%d（%s）: %s' % (len(res), '／'.join(('%s %d' % (k, len(v)) for k, v in byk.items())), ' | '.join((res[i][0][:28] for i in range(min(3, len(res)))))))
    MARKUP = re.compile('</?[A-Za-z][^>]{0,24}>')
    mk = [(i, l) for i, l in enumerate(lines, 1) if MARKUP.search(l) and l not in ALLOW]
    if mk:
        err.append('内联标记残留 ×%d 行（如 %s）: L%d %s' % (len(mk), '、'.join(sorted({m.group(0) for m in (MARKUP.search(x[1]) for x in mk)})[:4]), mk[0][0], mk[0][1][:30]))
    asc = [(i, l) for i, l in enumerate(lines, 1) if re.search('[A-Za-z]', l) and l not in ALLOW]
    if asc:
        warn.append('含拉丁字母 ×%d 行（按来源分类，可分组：①原文 ②脚本/资源残留 ③控制码；行号 %s…）: %s' % (len(asc), ','.join((str(x[0]) for x in asc[:8])), ' | '.join((x[1][:26] for x in asc[:3]))))
    dq = [l for l in lines if '"' in l]
    if dq:
        warn.append('半角引号 `"` ×%d 行（日文正文应为「」；多为脚本引号/参数解析错）: %s' % (len(dq), ' | '.join((l[:30] for l in dq[:3]))))
    LEAD_PUNCT = ('、', '。', '，', '．', ',', '.', '）', ')', '」', '』', '】', '〕')
    leadp = [l for l in lines if l[:1] in LEAD_PUNCT and l not in ALLOW]
    if leadp:
        msg = '行首孤立标点 ×%d（前文被切/源数据分页）: %s' % (len(leadp), ' | '.join((l[:30] for l in leadp[:3])))
        warn.append(msg + '（结构探针，须按源边界核对）')
    if len(lines) >= 300 and (not is_en):
        n_period = text.count('。')
        n_comma = text.count('、')
        n_end_period = sum((1 for l in lines if l.endswith('。')))
        n_end_other = sum((1 for l in lines if l[-1:] in ('、', '…', '‥', '！', '？', '」', '』', '）')))
        if n_period == 0:
            msg = '全篇 0 个句号「。」（%d 行；行尾其他收束标点 %d 行）' % (len(lines), n_end_other)
            if ENGINE.get('no-final-period'):
                warn.append(msg + '—— 已登记引擎判据 `#@no-final-period`：%s' % ENGINE['no-final-period'])
            else:
                warn.append(msg + '—— 疑句号被清洗（实例：写在 cp932 0x8140 槽 ⇒ 解出全角空格后被当填充删掉）')
        elif n_end_period == 0:
            msg = '行尾 0 个句号「。」（全篇 %d 个；行尾其他收束标点 %d 行）' % (n_period, n_end_other)
            if ENGINE.get('no-final-period'):
                warn.append(msg + '—— 已登记引擎判据 `#@no-final-period`：%s' % ENGINE['no-final-period'])
            else:
                warn.append(msg + '—— 疑行尾标点被清洗（若确为原文：先在报告 §品检 举证「块内句号正常／块尾其他标点齐全／非分页切断」，再在 allow 文件登记 `#@no-final-period: 证据要点`）')
        elif n_period < len(lines) * 0.05:
            warn.append('句号「。」仅 %d 个 / %d 行 —— 比例偏低，请人工确认' % (n_period, len(lines)))
        if n_period and n_comma > n_period * 5:
            warn.append('顿号「、」%d 远多于句号「。」%d（>5×）—— 疑句号丢失' % (n_comma, n_period))
    HIRA_CHK = re.compile('[\\u3040-\\u309f]')
    lc = collections.Counter(lines)
    plate = [l for l in lines if NAME_PLATE.match(l) and lc[l] >= 2 and (not HIRA_CHK.search(l.strip('!！'))) and (l not in ALLOW)]
    _INNER = re.compile('^[!！]?【(.*)】$')

    def _is_fx(l):
        m = _INNER.match(l)
        return bool(m.group(1)) and all((ch in ALLOWED_SYM for ch in m.group(1)))
    fx = [l for l in plate if _is_fx(l)]
    plate = [l for l in plate if not _is_fx(l)]
    if fx:
        warn.append('符号のみ括弧行（无言演出，保留） ×%d: %s' % (len(fx), ' | '.join(fx[:3])))
    if plate:
        err.append('独立名字札行 ×%d: %s' % (len(plate), ' | '.join(plate[:3])))
    pre = []
    _heads = collections.Counter((l.split('】', 1)[0] for l in lines if NAME_PREFIX_BRACKET.match(l)))
    for l in lines:
        if not NAME_PREFIX_BRACKET.match(l) or NAME_PLATE.match(l) or NAME_PREFIX_BRACKET_OK.match(l):
            continue
        head = l.split('】', 1)[0]
        if HIRA_CHK.search(head):
            continue
        if _heads[head] < 2:
            continue
        rest = l.split('】', 1)[1] if '】' in l else ''
        if rest[:1] in ('', '「', '『', '（', '(', ' ', '\u3000') and l not in ALLOW:
            pre.append(l)
    if pre:
        err.append('行首【名】＋正文 ×%d（可见名札也须去包装；源文词条可精确登记例外）: %s' % (len(pre), ' | '.join((l[:30] for l in pre[:3]))))
    if inline_name:
        warn.append('`--inline-name` 已废弃：名札按实际可见性处理，仍不保留人为括弧包装')
    pre2 = [l for l in lines if NAME_PREFIX_COLON.match(l) and re.search('[ぁ-んァ-ヶ一-龯]', NAME_PREFIX_COLON.match(l).group(0)) and (not re.search('送信者|受信者|件名|宛先|差出人|本文|注意|追伸|ＰＳ|Ｑ|Ａ|コメント|返信|投稿者|作成者|タイトル|日時|件名|日程|予定|場所|日付|時刻', NAME_PREFIX_COLON.match(l).group(0))) and (not re.search('^[第＃#]?[0-9一二三四五六七八九十０-９]{0,3}[幕章話節]', NAME_PREFIX_COLON.match(l).group(0))) and (not re.match('.{0,8}[0-9０-９][：:][0-9０-９]', l)) and (l not in ALLOW)]
    if pre2:
        err.append('行首「名前：」×%d: %s' % (len(pre2), ' | '.join((l[:30] for l in pre2[:3]))))
    for nm in names:
        c = text.count(nm)
        if c == 0:
            warn.append('主角名 %r 未出现（疑插入宏被当空控制码丢弃）' % nm)
        elif not quiet:
            print('  [i] 主角名 %r 出现 %d 行' % (nm, sum((1 for l in lines if nm in l))))
    merged = merged_candidates(lines)
    if not quiet:
        print('  [i] 版式声明：%s；紧邻拼接候选 %d 处（不代表源码页数）' % ('双版对照' if dual else '单版', merged))
    if expect_dual and (not dual):
        err.append('`--expect-dual` 要求源码已证的 `--dual` 声明')
    if layout_map:
        page_count, layout_errors = validate_layout(layout_map, lines, dual, expect_dual)
        err.extend(layout_errors)
        if not quiet:
            print('  [i] 来源页映射：%d 个多段页' % page_count)
    elif dual and (not merged):
        warn.append('双版声明未检出紧邻拼接候选；按源页映射核对，可能受姓名包装影响')
    elif merged and (not dual):
        warn.append('紧邻拼接候选 ×%d；单版不据此改判，按来源检查是否巧合同文或误合并' % merged)
    if report:
        try:
            with open(report, encoding='utf-8-sig') as f:
                mode = report_format(f.read())
            if mode is None:
                err.append('报告未声明版式（需独立「版式：双版对照／单版」字段）: %s' % report)
            elif (mode == 'dual') != dual:
                err.append('报告版式与 `--dual` 声明不一致')
        except (OSError, ValueError) as exc:
            err.append('报告版式无法读取：%s' % exc)
    blank = sum((1 for l in lines if l.strip() == ''))
    if blank:
        warn.append('空行 ×%d（规范要求不留空行）' % blank)
    longl = [(i + 1, disp_width(l)) for i, l in enumerate(lines) if disp_width(l) > maxlen]
    if longl:
        warn.append('超长行(>%g 宽) ×%d，例如 L%d (%g 宽): %s' % (maxlen, len(longl), longl[0][0], longl[0][1], lines[longl[0][0] - 1][:40]))
    dup = [(i + 2, lines[i + 1]) for i in range(len(lines) - 1) if lines[i] and lines[i] == lines[i + 1]]
    if dup:
        warn.append('相邻重复行 ×%d: L%d %r' % (len(dup), dup[0][0], dup[0][1][:40]))
    leadsp = sum((1 for l in lines if l.startswith('\u3000')))
    if leadsp and (not quiet):
        print('  [i] 行首全角空格 ×%d（多为游戏内刻意缩排，可保留）' % leadsp)
    MACRO = re.compile('@[A-Za-z_]\\w*|%[-0-9.$*]*[A-Za-z]|\\\\[A-Za-z]{1,}|＆{2,}|&&|\\*\\*[A-Z]{2,}|#\\s*[Nn]ame\\[\\d+\\]|\\$\\{[^}]{1,24}\\}|%[a-z][a-z_]{2,}%|<[a-z]{3,12}>')
    mac = [(i + 1, m.group()) for i, l in enumerate(lines) for m in [MACRO.search(l)] if m and l not in ALLOW]
    if mac:
        err.append('未解析插入宏/占位符 ×%d（插入宏未被还原；若确为原文 ASCII 再单列）: %s' % (len(mac), ' | '.join(('L%d %r' % (i, s) for i, s in mac[:4]))))
    bad_chars = {}
    for i, l in enumerate(lines):
        for ch in l:
            o = ord(ch)
            if o < 128 or ch in ALLOWED_SYM or is_jp(ch):
                continue
            bad_chars.setdefault(ch, []).append(i + 1)
    if bad_chars:
        sample = ', '.join(('%r(L%d)' % (ch, v[0]) for ch, v in list(bad_chars.items())[:8]))
        warn.append('非日文字符 %d 种：%s' % (len(bad_chars), sample))
    CJK = lambda ch: 12352 <= ord(ch) <= 12543 or 13312 <= ord(ch) <= 19903 or 19968 <= ord(ch) <= 40959 or (12288 <= ord(ch) <= 12351) or (65281 <= ord(ch) <= 65376) or (65504 <= ord(ch) <= 65518)
    inv = {}
    for i, l in enumerate(lines):
        for ch in l:
            if ch == '\n' or ch == '\r' or CJK(ch):
                continue
            inv.setdefault(ch, []).append(i + 1)
    base_path = os.path.join(os.path.dirname(os.path.abspath(path)), '..', '解析报告', 'allow', os.path.basename(path)[:-4] + '.charset')
    base = None
    if os.path.exists(base_path):
        base = set()
        for l2 in Path(base_path).read_text(encoding='utf-8').splitlines():
            l2 = l2.rstrip('\n')
            if l2 and (not (l2.startswith('# ') or l2.startswith('#@'))):
                base.add(l2[0])
    if init_charset:
        preflight_targets([base_path], [path])
        write_new(base_path, ('# 非日文字符台账（每行一个字符，首字符生效；人工核对后生成）\n' + '\n'.join(('%s\t%d' % (ch, len(v)) for ch, v in sorted(inv.items(), key=lambda kv: -len(kv[1])))) + '\n').encode('utf-8'))
        print('  [i] 非日文字符台账已生成：%s（%d 种）' % (base_path, len(inv)))
    elif base is None:
        err.append('非日文字符台账缺失（%s）；先人工核对非日文字符后用 --init-charset 生成' % os.path.basename(base_path))
    else:
        fresh = {ch: v for ch, v in inv.items() if ch not in base}
        if fresh:
            sample = ', '.join(('%r×%d(L%d)' % (ch, len(v), v[0]) for ch, v in sorted(fresh.items(), key=lambda kv: -len(kv[1]))[:8]))
            err.append('未备案的非日文字符 ×%d 种：%s' % (len(fresh), sample))
    if inv and (not quiet):
        top = ', '.join(('%r×%d' % (ch, len(v)) for ch, v in sorted(inv.items(), key=lambda kv: -len(kv[1]))[:12]))
        print('  [i] 非日文字符台账 %d 种：%s' % (len(inv), top))
    widths = sorted((disp_width(l) for l in lines)) or [0]
    print('=== %s ===' % path)
    print('  行数 %d / 字节 %d / 最长 %g 宽 / 中位 %g 宽' % (len(lines), len(raw), widths[-1], widths[len(widths) // 2]))
    for m in err:
        print('  [E] ' + m)
    for m in warn:
        print('  [W] ' + m)
    if not err and (not warn):
        print('  ✅ 全部检查通过')
    return len(err) == 0

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('files', nargs='+')
    ap.add_argument('--name', action='append', default=[])
    ap.add_argument('--maxlen', type=float, default=200.0)
    ap.add_argument('--quiet', action='store_true')
    ap.add_argument('--init-charset', action='store_true', help='生成该作的「非日文字符台账」基线（人工核对后使用）')
    ap.add_argument('--allow', help='已按来源核实的精确原文例外，每行一条；#@key: 证据 可记录引擎说明')
    ap.add_argument('--inline-name', action='store_true', help='废弃兼容参数；不再豁免名札括弧包装')
    ap.add_argument('--dual', action='store_true', help='声明源码已证的双版；拼接扫描不自动决定版式')
    ap.add_argument('--expect-dual', action='store_true', help='要求已证 --dual 声明；有 --layout-map 时检查至少一项合并页')
    ap.add_argument('--report', help='解析报告 md：要求内含「版式：双版对照／单版」声明')
    ap.add_argument('--layout-map', help='提取器输出的页映射 JSON；验证段行/合并行，行号从 1 开始')
    a = ap.parse_args()
    allow = []
    engine = {}
    if a.allow:
        raw_allow = [l.rstrip('\r') for l in Path(a.allow).read_text(encoding='utf-8-sig').split('\n') if l.strip()]
        for l in raw_allow:
            if l.startswith('#@'):
                k, _, v = l[2:].partition(':')
                engine[k.strip()] = v.strip()
        allow = [l for l in raw_allow if not l.startswith('#@')]
        print('白名单 %d 条 + 引擎判据 %d 条（%s）' % (len(allow), len(engine), a.allow))
    ok = True
    for f in a.files:
        ok &= check(f, a.name, a.maxlen, a.quiet, allow, a.inline_name, a.dual, a.expect_dual, a.report, engine, a.init_charset, a.layout_map)
        print()
    print('RESULT:', 'PASS' if ok else 'FAIL(有 ERROR)')
    sys.exit(0 if ok else 1)
if __name__ == '__main__':
    main()
