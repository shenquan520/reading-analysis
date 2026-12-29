#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""阅读分析结果 → 网页 生成器
用法: python analysis_to_html.py <分析结果.json> [-o 输出.html]

反模式层（条件触发）：JSON 里给 user_note（使用者自述）即自动匹配，
或用 anti_patterns 显式指定（错选项构造 / 错因归类 / 主动点名三类靠 agent 判定）。
不命中则不出现在交付里。

逐题字段（**缺口栏与可迁移原则是规范里的「逐题必填」**，原文见 SKILL.md「交付结构定格」）：
  questions[].gap       缺口：没有卡能解释的判断（**无则写「无」**）——规范称其为「最值钱的产出」
  questions[].transfer  可迁移原则：这道题的解法能迁移到哪类题
  · 中文键同样接受：`缺口` / `可迁移原则`
  · 缺了不报错，但**会往 stderr 告警**（不静默）——学生看的页面里不塞占位符
  · 二者任一存在即渲染；`gap` 为空但 `transfer` 有值时，缺口渲染成「无」（规范用词）

选项原文（**第十二轮新增，提示级**）：
  questions[].options   该题的 A/B/C/D 原文——三种写法都吃：
                        ① {"A": "…", "B": "…"} ② [{"key":"A","text":"…"}] ③ ["…", "…"]
  · 为什么要有：页面里「干扰项为什么错」这段，**读者看不到选项本身就没法自己复核**，
    只能回去翻卷子。教具的价值在「学生能自己重走一遍判断」。
  · 没给不报错，但会往 stderr 打 `[tip]`（**提示级，暂非必填**——待产品口径确认后升为必填）

使用者自述（**第二十轮补：模板早就有、渲染器此前不读**）：
  questions[].user_wrong_choice  使用者当时选的错项 → 渲染成「你当时选的是 X」
  questions[].user_thinking      使用者当时的思路 → 渲染成「你的思路：…」（支持换行）
  · 中文键同样接受：`用户错选` / `用户思路`
  · 为什么必须有：这是**错题归因最核心的信息**。SKILL.md 自己写着「喂错题时给三样最有效：
    ①原文 ②哪题错+正确答案 ③**你当时为什么选错**」——第三样此前只进 JSON，不进页面。
  · 二者任一存在即渲染；都没有则整块不出现（不占位）

复盘前缀（随场景变化，**不要写死**）：
  review.kind = "错题" → 「错题归因：」 ／ "要点" → 「本题要点：」
  未声明 → **中性「归因：」**（脚本不替使用者假定「本次有错题」）

双通道验证（**第二十轮补：模板声明了、此前渲染器不读**）：
  review.dual_channel   A032 双通道：局部通道结论 / 整体通道结论 / 是否同答
  · 为什么必须有：这是本 skill 被反复称为「主力卡」的核心方法论，
    **只进 JSON 不进页面 = 方法论没交付**。与 questions[].user_thinking 同批发现。
  ⚠️ 与反模式条幅同一套做法：**硬编码前缀 + 场景会变 = 断言使用者没做过的事**。
"""
import json, pathlib, sys, html as H, re

BASE = pathlib.Path(__file__).parent
ROOT = BASE.parent                      # skill 根：references/ 与 dist/ 的上一级
sys.path.insert(0, str(BASE))
import anti_patterns as aps             # 反模式实现（与 build_standalone_analysis.py 共用）

CSS = """
body{font-family:-apple-system,"PingFang SC","Microsoft YaHei",sans-serif;max-width:780px;margin:0 auto;padding:24px 18px 60px;color:#1f2328;line-height:1.75;background:#fff}
h1{font-size:20px;border-bottom:3px solid #4f8cff;padding-bottom:10px;margin-top:0}
h2{font-size:16px;border-left:5px solid #4f8cff;padding-left:12px;background:#f6f8fa;padding:6px 12px;margin:26px 0 10px}
h3{font-size:14px;margin:16px 0 6px}
.meta{color:#57606a;font-size:12.5px;margin-bottom:18px}
.flow{background:#f0f4ff;border:1px solid #d0e2ff;border-radius:8px;padding:10px 14px;font-size:13.5px;margin:8px 0}
/* 段落层 5 件套 */
.p-func{background:#e8f1ff;padding:6px 12px;font-size:13px;font-weight:700;color:#185FA5;border-bottom:1px solid #d0e2ff}
.p-zh{padding:8px 12px;font-size:13.5px;line-height:1.9;color:#3a4450;background:#fafbfc;border-top:1px dashed #e3e8ee}
.p-sum{padding:8px 12px;font-size:13px;line-height:1.8;background:#f6f9ff;border-top:1px solid #e8eefb;color:#1f2328}
.p-rel{padding:8px 12px;font-size:13px;line-height:1.8;background:#f7fdf9;border-top:1px solid #e6f3ec;color:#1f2328}
.p-rel b,.p-sum b{color:#185FA5}
table{border-collapse:collapse;width:100%;margin:8px 0;font-size:13px}
th,td{border:1px solid #d0d7de;padding:6px 10px;text-align:left;vertical-align:top}
th{background:#f0f4ff;font-weight:600}
.q{border:1px solid #d0d7de;border-radius:10px;padding:12px 16px;margin:14px 0}
.q .qn{font-weight:700;color:#185FA5}
.q .ans{display:inline-block;background:#4f8cff;color:#fff;padding:2px 10px;border-radius:12px;font-size:13px;font-weight:700;margin:4px 0}
.q .why{background:#f6f8fa;border-radius:6px;padding:8px 12px;font-size:13px;margin:8px 0}
.q .mine{background:#fff7ed;border-left:3px solid #f59e0b;border-radius:6px;padding:8px 12px;font-size:13px;margin:8px 0;color:#7c2d12}
.q .cards{font-size:12px;color:#57606a}
.wrong{font-size:12.5px;color:#a11;margin:2px 0}
.wrong b{color:#a11}
.take{background:#f0f4ff;border-radius:8px;padding:10px 14px;font-size:13px;margin:6px 0}
.stuck{background:#fbfaf5;border:1px solid #e8e2cf;border-left:3px solid #c9a227;border-radius:6px;padding:10px 14px;font-size:13px;margin:8px 0}
.stuck .en{font-style:italic;color:#444;display:block;margin-bottom:5px}
.stuck .zz{margin-top:4px}
.dual{background:#eefbf3;border-radius:8px;padding:10px 14px;font-size:13px;margin:6px 0;color:#14532d}
.gap{background:#1a1a1a;color:#e5e7eb;border-radius:8px;padding:8px 14px;margin-top:8px;font-size:14px}
.note{background:#f0f4ff;border-radius:8px;padding:8px 14px;margin-top:6px;font-size:13px}
.opts{background:#fafbfc;border:1px solid #e3e8ee;border-radius:8px;padding:8px 10px;margin:8px 0;font-size:14px}
.opt{display:flex;gap:8px;padding:2px 0;line-height:1.6}
.opt-k{flex:0 0 20px;font-weight:700;color:#185FA5}
.opt-t{flex:1 1 auto}
blockquote{border-left:4px solid #4f8cff;margin:10px 0;padding:8px 14px;background:#f6f8fa;color:#444;font-size:13.5px}
code{background:#f0f2f5;padding:1px 5px;border-radius:4px;font-size:12.5px}
/* 便利贴内部分支标签（2026-09-02：点卡→选「本题运用/知识原理」分支，纯CSS无JS） */
.tabr{display:none}
.tablabel{cursor:pointer;display:inline-block;padding:4px 14px;border-radius:14px;background:#eef1f4;color:#57606a;font-size:12.5px;margin:10px 8px 0 0;user-select:none}
input.ca:checked ~ label.la,input.cb:checked ~ label.lb{background:#4f8cff;color:#fff;font-weight:700}
.pane{display:none;padding:10px 2px 0}
input.ca:checked ~ .pane-a,input.cb:checked ~ .pane-b{display:block}
/* 便利贴卡片（2026-09-02：依据卡点开看内容，贴纸上墙样式） */
.cnote{background:linear-gradient(#fffbe6,#fff7cc);border:1px solid #e8d98a;border-radius:4px;box-shadow:2px 3px 8px rgba(0,0,0,.10);margin:10px 0;transform:rotate(-.4deg);position:relative;font-size:12.5px}
.cnote::before{content:"";position:absolute;top:-9px;left:50%;width:70px;height:18px;margin-left:-35px;background:rgba(255,230,120,.75);border:1px solid rgba(200,170,60,.35);transform:rotate(-2deg)}
.cnote>summary{cursor:pointer;list-style:none;padding:10px 14px;font-weight:700;color:#7a5c00;user-select:none}
.cnote>summary::-webkit-details-marker{display:none}
.cnote>summary::after{content:"▸ 点开看卡";float:right;color:#b08d00;font-weight:400;font-size:11.5px}
.cnote[open]>summary::after{content:"▾ 收起"}
.cnote .cnote-body{padding:0 14px 12px;color:#4a3f00;line-height:1.7}
.cnote .cnote-h{display:block;font-weight:700;margin:8px 0 2px;color:#6b5200}
.cnote .cnote-q{border-left:3px solid #e0c95e;padding-left:8px;margin:4px 0;color:#7a5c00}
/* 卡原文里的 markdown 表格 → 真表格（2026-09-27）。
   此前每个表格行被渲染成一行 11.5px 的小字，92 行表格在页面上是**一叠裸竖线**，
   行列关系全靠读者自己数 —— 这是「文字排版」投诉里最显眼的一处。 */
.cnote .ctable{border-collapse:collapse;width:100%;margin:8px 0;font-size:12px;line-height:1.55}
.cnote .ctable th,.cnote .ctable td{border:1px solid #e6d9a8;padding:4px 7px;text-align:left;vertical-align:top}
.cnote .ctable th{background:#fdf6dd;font-weight:700;color:#6b5200;white-space:nowrap}
.cnote .ctable td{color:#4a3f00}
"""

def esc(s):
    return H.escape(str(s))

CARDS_DIR = BASE.parent / 'references' / 'cards'

def _inline(t: str) -> str:
    t = esc(t)
    # 3 个以上连续星号 → 归一成 2 个（库里有实例：B052 那句「****⚠️ 硬天花板注记…**」）。
    # 那是 markdown 写法瑕疵，不归一的话下面正则配不上，页面上会留一串字面星号。
    t = re.sub(r'\*{3,}', '**', t)
    # re.S：卡原文里有跨行的加粗（例：「⚠️ 硬天花板注记：…（很长）…」跨了两行），
    # 不加 DOTALL 就解析不到，页面上会留下字面星号。
    t = re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', t, flags=re.S)
    t = re.sub(r'`([^`]+)`', r'<code>\1</code>', t)
    return t

def _is_sep_row(t: str) -> bool:
    """markdown 表格的 `|---|---|` 分隔行。"""
    return bool(re.fullmatch(r'[\-:|\s]+', t)) and '|' in t

def _split_row(t: str):
    t = t.strip()
    if t.startswith('|'):
        t = t[1:]
    if t.endswith('|'):
        t = t[:-1]
    return [c.strip() for c in t.split('|')]

def _table_html(rows) -> str:
    """把连续的 markdown 表格行渲染成真 `<table>`。

    2026-09-27 新增。此前每行只被塞进一个 11.5px 的 span，
    表格在页面上是**一叠裸竖线**（本次交付 92 行），行列关系全靠读者自己数。
    首行当表头（markdown 惯例），`|---|---|` 分隔行丢弃；
    各行列数不一致时按最宽的一行补空单元格 —— 宁可留空格，也不让表格错位。
    """
    body = [_split_row(r) for r in rows if not _is_sep_row(r)]
    body = [c for c in body if any(x for x in c)]
    if not body:
        return ''
    width = max(len(c) for c in body)
    body = [c + [''] * (width - len(c)) for c in body]
    out = ['<table class="ctable">']
    out.append('<tr>' + ''.join(f'<th>{_inline(x)}</th>' for x in body[0]) + '</tr>')
    for row in body[1:]:
        out.append('<tr>' + ''.join(f'<td>{_inline(x)}</td>' for x in row) + '</tr>')
    out.append('</table>')
    return '\n'.join(out)

def md_to_html(md: str) -> str:
    out = []
    rows = []                     # 累积中的表格行

    def flush():
        if rows:
            out.append(_table_html(rows))
            rows.clear()

    for ln in md.splitlines():
        t = ln.strip()
        if not t:
            flush()               # 空行结束表格
            continue
        # 表格行要**先判、并累积**：判据是「连续的 | 行」，
        # 不能沿用下面那条 `fullmatch('[\-:|\s]+') then continue`（它会把分隔行直接丢掉，
        # 于是剩下的表格行各判各的，永远拼不成一张表）。
        if t.startswith('|') and t.count('|') >= 2:
            rows.append(t)
            continue
        flush()
        if re.fullmatch(r'[\-:|\s]+', t):
            continue
        m = re.match(r'^(#{1,4})\s+(.*)', t)
        if m:
            out.append(f'<span class="cnote-h">{_inline(m.group(2))}</span>')
        elif t.startswith('>'):
            out.append(f'<div class="cnote-q">{_inline(t.lstrip("> "))}</div>')
        elif t.startswith(('- ', '* ')):
            out.append('• ' + _inline(t[2:]) + '<br>')
        else:
            out.append(_inline(t) + '<br>')
    flush()                       # 文末收尾
    return '\n'.join(out)

def strip_coords(md: str):
    """剥离训练材料内部坐标（用户看不到那些材料）：PRACTICE NN、讲义 pNN、书内 NN、《英文篇名》、QNN 题号、case-N 案例号。"""
    md = re.sub(r'[（(][^（）()]*?(?:PRACTICE\s*\d+|讲义\s*p\d+|书内\s*\d{2,3}|case-\d+)[^（）()]*[）)]', '', md, flags=re.I)
    md = re.sub(r'（讲义\s*p\d+[^）]*）|（书内\s*\d{2,3}[^）]*）', '', md)
    md = re.sub(r'PRACTICE\s*\d+\s*《[^》]*》[：:]?\s*', '', md, flags=re.I)
    md = re.sub(r'PRACTICE\s*\d+[：:.\s]*', '', md, flags=re.I)
    md = re.sub(r'讲义\s*p\d+\s*(原话)?[：:]?\s*', '', md)
    md = re.sub(r'书内\s*[\d.]+(-[\d.]+)?[：:]?\s*', '', md)
    md = re.sub(r'（?见?\s*B042\s*§[\d.]+\s*）?', lambda m: '', md) if False else md
    md = re.sub(r'《[A-Za-z][^》]{2,40}》', '原文', md)
    md = re.sub(r'(?<![A-Za-z0-9])Q\d{1,3}(?![0-9])', '', md)
    md = re.sub(r'（case-\d+\s*）|（见\s*case-\d+）', '', md)
    # ⚠️ 只压**空格与制表符**，绝不碰换行（2026-09-27 修）。
    # 旧写法 `\s{2,}` → ` ` 里 `\s` **包含 `\n`**，于是把 markdown 的块分隔（空行）
    # 一起吃掉：`标题\n\n正文` 变成 `标题 正文` 一行。
    # 后果（实测本次交付的 7 张卡）：**290 处段落结构被压平** ——
    # `## 一、用法`、`---` 分隔线、表格行统统黏进上一行，
    # 页面上出现字面的 `##`、`---`，标题退化成正文里的一串字符。
    # 而 `md_to_html()` 是按行判块的（`^#{1,4}` / `^|` / `^>`），行结构一没，它整套逻辑就废了。
    # 本行的原意只是「删掉坐标后收掉多余空格」，用 `[ \t]` 就够，多吃的换行纯属误伤。
    md = re.sub(r'[ \t]{2,}', ' ', md)
    md = re.sub(r' ([，。；：、])', r'\1', md)
    return md

_RE_HEADING = re.compile(r'^(#{1,6})\s*(.*)$')

# —— 交付件脱敏（2026-09-27 立）——
#
# 为什么需要：交付件由**本地卡文件**渲染，而卡文件天生带着溯源措辞
# （「（2026-09-05 ○○补充）」这类，全库 **114 处**），以及内部台账名。
# 这些对读者是纯噪音，也是内部流程信息 ——
# **实测已交付出去的那份 PDF 里就带着 3 处 + 1 处**（2026-09-27 查）。
# 判据：交付件面向学生，只该出现「知识」，不该出现「谁补的、记在哪个台账里」。
#
# ⚠️ 术语清单**绝不写在本文件里**：本脚本是随包发布的（在 sync_export 的 SCRIPT_FILES 里），
#    把要藏的称呼写进来，等于亲手把它写进公开包。
#    改为读**包外配置**——与审计工具 / sync_export 读同一份，
#    遵循项目既有约定：「列着要藏什么的清单，其本身是泄漏面，必须放包外」。
#    读不到时（公开包读者：卡库本已脱敏，且没有这份配置）→ 不替换，行为与从前一致。
_SKILL_CONFIG_DIR_ENV = "SKILL_AUDIT_CONFIG_DIR"
_delivery_markers_cache = None


def _delivery_markers():
    """从包外配置取内部标记清单（与审计/sync_export 同一套路径推导规则）。"""
    global _delivery_markers_cache
    if _delivery_markers_cache is not None:
        return _delivery_markers_cache
    markers = []
    try:
        import os
        base = os.environ.get(_SKILL_CONFIG_DIR_ENV) or os.path.expanduser(
            "~/.workbuddy/skills-config")
        name = ""
        skill_md = BASE.parent / 'SKILL.md'
        if skill_md.is_file():
            for ln in skill_md.read_text(encoding='utf-8').splitlines()[:40]:
                m = re.match(r'^\s*name:\s*(.+?)\s*$', ln)
                if m:
                    name = m.group(1).strip()
                    break
        fp = pathlib.Path(base) / f"{name or BASE.parent.name}.audit.json"
        if fp.is_file():
            markers = json.loads(fp.read_text(encoding='utf-8')).get('internal_markers') or []
    except Exception:
        markers = []
    _delivery_markers_cache = [str(m) for m in markers if m]
    return _delivery_markers_cache


def sanitize_delivery(md: str) -> str:
    """交付件脱敏：删掉内部称呼/内部台账名，保留它们旁边的事实（日期等）。

    处置选的是**删词**而不是**换词**：
      `（2026-09-05 ○○补充）` → `（2026-09-05 补充）`
    日期是有用的（读者能看出这条是后续修订），称呼对人没用。
    换成占位词（如「编者」）在这类句子里读起来更怪，而删词不需要发明任何新措辞 ——
    「不新增要维护的措辞」比「多一个看起来更完整的说法」便宜。
    """
    markers = _delivery_markers()
    if not markers:
        return md
    for m in markers:
        md = md.replace(m, '')
    # 清掉删词留下的残迹：空括号、括号内多余空格、标点前的空格
    md = re.sub(r'[（(]\s*[）)]', '', md)
    md = re.sub(r'[（(][ \t]+', '（', md)
    md = re.sub(r'[ \t]+[）)]', '）', md)
    md = re.sub(r'[ \t]{2,}', ' ', md)
    md = re.sub(r'[ \t]+([，。；：、])', r'\1', md)
    return md

def strip_source(md: str):
    """便利贴显示时切掉「来源与版本」**那一节** + 内部坐标（2026-09-02 立；09-27 修切法）。

    —— 为什么非修不可 ——
    旧写法是 `md[:md.find('来源与版本')]`，即**从该处一路切到文件结尾**，不是只切那一节。
    但卡模板里「来源与版本」是**第六节**（`## 六、来源与版本`），并不是全文最后一节；
    卡模型演进中还会在它**之后**追加 ⭐ 增强 / 补注 / 新章节 —— 这些全是正文，全被静默删掉。

    实测全库 123 张卡：**45 张（36.6%）**有正文小节落在切点之后
    （`011-reiteration` 丢 11 节、`016-speech-act` 丢 7 节、`010-polarity-agreement` 丢 5 节）。
    交付件里读者点开卡看到的是**残缺内容**，而页面上下**没有任何提示** ——
    这与「B086 索引漏登记」「长难句没渲染」是同一个病：**承诺的 ≠ 实现的**。
    而且这里比前两次更糟：前两次是**少渲染**，这次是**主动删内容**。

    —— 改后的判据 ——
    只删「来源与版本」那一节：从它的标题行起，到**下一个同级或更高级标题**之前。
    节标题允许写成裸行（库里有实例：`024-qixuanwu.md` 写成不带 `##` 的「来源与版本」），
    裸行按 `##` 级处理。

    这属于「判据要指向事实」的一次应用：**要删的是「一节」，不是「一条尾巴」**。
    """
    lines = md.splitlines()

    # ① 定位「来源与版本」所在行（标题 / 裸行都认），取到它的级别
    start, level = None, None
    for i, ln in enumerate(lines):
        if '来源与版本' not in ln:
            continue
        m = _RE_HEADING.match(ln.strip())
        if m:
            start, level = i, len(m.group(1))
        else:
            start, level = i, 2          # 裸行 → 视作 `##` 级
        break

    if start is not None:
        # ② 找下一个同级或更高级标题；找不到就切到结尾（说明它本来就是最后一节）
        end = len(lines)
        for j in range(start + 1, len(lines)):
            m = _RE_HEADING.match(lines[j].strip())
            if m and len(m.group(1)) <= level:
                end = j
                break
        head = lines[:start]
        # ③ 清掉切点前留下的孤立空行与分隔线，免得出现连续两条 `---`
        while head and (not head[-1].strip()
                        or re.fullmatch(r'[-*_]{3,}', head[-1].strip())):
            head.pop()
        lines = head + lines[end:]

    md = strip_coords('\n'.join(lines))
    md = sanitize_delivery(md)
    return md.rstrip() + '\n'

def _card_title(path):
    """读卡文件首行标题，去掉编号前缀。"""
    try:
        for ln in path.read_text(encoding='utf-8').splitlines():
            if ln.startswith('# '):
                t = ln[2:].strip()
                import re as _re
                return _re.sub(r'^[AB]?\d{3}\s*', '', t)
    except Exception:
        pass
    return ''

def resolve_card(label: str):
    """按卡名定位卡文件：B048 / A003 / R1 编号优先，其次主题名模糊匹配。"""
    m = re.match(r'^\s*([ABR])(\d{1,3})', label)
    dirs = {'A': 'A-analysis', 'B': 'B-skills', 'R': 'REVIEW'}
    if m:
        d = CARDS_DIR / dirs[m.group(1)]
        if d.exists():
            # ⚠️ R 系卡的文件名**本身就是 `R1-…`**，不是 `001-…`（2026-09-27 修）。
            # 旧写法一律 `zfill(3)` → 拿 `REVIEW/001-*.md` 去 glob，**永远匹配不到**，
            # 于是 R1~R5 这 5 张卡在交付件里恒显示「（未找到卡文件）」。
            # 属于「声明支持、实际死代码」—— 与「长难句声明了没渲染」同一类。
            # A/B 系仍是三位数字（A003→003-…），保持原样。
            pat = f'R{m.group(2)}-*.md' if m.group(1) == 'R' else m.group(2).zfill(3) + '-*.md'
            for f in sorted(d.glob(pat)):
                return f
    for sub in ('B-skills', 'A-analysis', 'REVIEW'):
        d = CARDS_DIR / sub
        if d.exists():
            for f in sorted(d.glob('*.md')):
                if f.stem in label or label in f.stem:
                    return f
    return None

def _paragraph_blocks(data: dict):
    """把交付 JSON 里的段落数据**归一化**成 5 件套列表。

    容忍的写法（三个零记忆冷启动实测各自造了不同的，全部兼容）：
      A. passage.items = [{"en","zh","function","summary","relation"}, …]
      B. passage.paragraphs + 平行数组 functions / translations / summaries / relations
      C. 顶层或 passage 内 paragraph_notes = [{"trans","function","summary","relation"}, …]（按序号合并）
         ⚠️ function 是**声明字段之一**，不是额外可选项（第九轮 N2 修：代码早就读它，文档漏写 →
            照文档字面写会静默丢掉段旨；门禁 fixture 因「比合同多给一个字段」而一直绿着，掩盖了这个缺口）
    字段别名：zh/trans/translation 视为译文；function/func/段旨 视为段旨；
             summary/段意概括 视为段意；relation/段间关系 视为段间关系。
    """
    ps = data.get("passage", {}) or {}
    items = ps.get("items") or []
    paras = ps.get("paragraphs") or []
    n = max(len(paras), len(items))
    if n == 0:
        return []

    def par(key, *aliases):
        v = ps.get(key) or []
        return v if isinstance(v, list) else []

    funcs = par("functions") or par("funcs")
    zh    = par("translations") or par("trans") or par("zh")
    summ  = par("summaries") or par("summary")
    rel   = par("relations") or par("relation")
    # paragraph_notes：顶层或 passage 内，两种都收
    notes = data.get("paragraph_notes") or ps.get("paragraph_notes") or []

    def pick(seq, i, *keys):
        if i < len(seq):
            it = seq[i]
            if isinstance(it, dict):
                for k in keys:
                    if it.get(k):
                        return it[k]
            elif it:
                return it
        return ""

    blocks = []
    for i in range(n):
        it = items[i] if i < len(items) and isinstance(items[i], dict) else {}
        note = notes[i] if i < len(notes) and isinstance(notes[i], dict) else {}
        blocks.append({
            "en":       it.get("en") or it.get("text") or (paras[i] if i < len(paras) else ""),
            "zh":       it.get("zh") or it.get("trans") or note.get("trans") or pick(zh, i, "zh", "trans") or "",
            # function 也要读 note（第八轮 M3）：注释里写法 C 只写了 paragraph_notes，
            # 若这里不读 note["function"]，照写法 C 字面写的 agent 会**静默丢掉段旨**
            "function": it.get("function") or it.get("func") or note.get("function") or note.get("func") or pick(funcs, i, "function", "func", "段旨") or "",
            "summary":  it.get("summary") or note.get("summary") or pick(summ, i, "summary", "段意概括") or "",
            "relation": it.get("relation") or note.get("relation") or pick(rel, i, "relation", "段间关系") or "",
        })
    return blocks


def _stuck_html(items, title="🔍 长难句剥离") -> str:
    """长难句块：原句 → 主干剥离 → 译文。

    ★ 第二十轮补实现。由来（做交付案例时踩到）：
      README 承诺交付含「**长难句剥离**」，SKILL.md 提到 6 处（八步流程第 4 步
      「挑 2-4 句，去修饰留主干」），模板也声明 `summary.stuck_sentences[].*` 是「渲染」——
      **但渲染器里 `stuck_sentences` 一次都没出现**，写了也进不了页面。
      又一处「文档承诺 ↔ 实现不符」，与门禁 12 守的那类同族。

    ★ 两个位置都收（两边各有来路）：
      · **题内** `questions[].stuck_sentences` —— SKILL.md 规范推荐：
        「归入该题解析的『推理』段（那是它真正起作用的地方），**不单开一节** ——
         单开会把它和题目割开，使用者看不出『这句难在哪、为什么导致选错』」。
      · **全文层** `summary.stuck_sentences` —— 模板 `_渲染说明` 声明的位置。
      两处都渲染、不互斥。
    """
    if not items:
        return ""
    if isinstance(items, dict):
        items = [items]
    rows = []
    for it in items:
        if isinstance(it, str):
            rows.append(f'<span class="en">{_inline(it)}</span>')
            continue
        if not isinstance(it, dict):
            continue
        en = it.get("text") or it.get("句子") or it.get("en") or ""
        zz = it.get("parse") or it.get("主干") or it.get("zh") or ""
        if not en and not zz:
            continue
        rows.append('<div style="margin:7px 0">'
                    + (f'<span class="en">{_inline(en)}</span>' if en else "")
                    + (f'<div class="zz">{_inline(zz).replace(chr(10), "<br>")}</div>' if zz else "")
                    + '</div>')
    if not rows:
        return ""
    return f'<div class="stuck"><b>{title}</b>' + "".join(rows) + '</div>'


def _para_html(b: dict) -> str:
    """单个段落块：原文 / 译文 / 段旨 badge / 段意概括 / 段间关系"""
    out = ['<div style="margin:12px 0;border:1px solid #d0d7de;border-radius:8px;overflow:hidden">']
    badge = f'📌 段旨 · {_inline(b["function"])}' if b["function"] else ''
    out.append(f'<div class="p-func">{badge}</div>')
    out.append(f'<div style="padding:10px 12px;font-size:14px;line-height:1.9">{esc(b["en"])}</div>')
    if b["zh"]:
        out.append(f'<div class="p-zh">{esc(b["zh"])}</div>')
    if b["summary"]:
        out.append(f'<div class="p-sum"><b>段意概括</b>：{_inline(b["summary"])}</div>')
    if b["relation"]:
        out.append(f'<div class="p-rel"><b>段间关系</b>：{_inline(b["relation"])}</div>')
    out.append('</div>')
    return "".join(out)


def _norm_options(raw):
    """归一化「选项原文」——三种写法都吃（第十二轮）

      A. {"A": "It cools...", "B": "...", …}
      B. [{"key": "A", "text": "It cools..."}, …]（也认 k/opt/label）
      C. ["It cools...", "...", ...]（按下标推 A/B/C/D）

    返回 [(键, 文本)]；给不出来返回 []（渲染器不猜、不塞占位符）。
    """
    if not raw:
        return []
    out = []
    if isinstance(raw, dict):
        for k in sorted(raw, key=lambda x: str(x)):
            t = raw[k]
            if isinstance(t, dict):
                t = t.get("text") or t.get("opt") or ""
            if str(t).strip():
                out.append((str(k), str(t).strip()))
    elif isinstance(raw, list):
        for i, it in enumerate(raw):
            if isinstance(it, dict):
                k = it.get("key") or it.get("k") or it.get("label") or "ABCD"[i:i+1]
                t = it.get("text") or it.get("opt") or it.get("t") or ""
            else:
                k, t = "ABCD"[i:i+1], it
            if str(t).strip():
                out.append((str(k), str(t).strip()))
    return out


# 复盘前缀标签（第十一轮 L3-2）——与反模式条幅同一套「声明式 + 中性兜底」做法
REVIEW_LABELS = {
    "错题": "错题归因：",        # 使用者提交了错选项 / 错因
    "要点": "本题要点：",        # 无错题，只是复盘要点
    "__neutral__": "归因：",     # **未声明 → 中性文案**，脚本不替使用者假定「这是错题」
}


def build(data: dict) -> str:
    AP_INDEX = aps.load_index(aps.index_path(ROOT))
    missing_gap = []             # 逐题收集「缺口/可迁移原则两项皆空」的题号（见收尾告警）
    missing_func = []            # 逐段收集「段旨缺失」的段号（第十二轮 P4：与 gap 告警口径对齐）
    missing_opts = []            # 逐题收集「未提供选项原文」的题号（第十二轮：提示级）
    out = ['<!DOCTYPE html><html lang="zh-CN"><head><meta charset="UTF-8">',
           '<meta name="viewport" content="width=device-width,initial-scale=1.0">',
           f'<title>{esc(data.get("title","阅读分析"))}</title>',
           f'<style>{CSS}{aps.CSS}</style></head><body>']
    # 标题
    out.append(f'<h1>📖 {esc(data.get("title","阅读分析"))}</h1>')
    if data.get("passage_source"):
        out.append(f'<div class="meta">来源：{esc(data["passage_source"])}</div>')
    # 日期 + 题型（第二十轮补：模板声明「渲染（页面抬头）」「渲染（题型行）」，
    # 但渲染器此前一次都没读 —— 是新加的「声明为渲染的字段，实现里得真有」这条判据查出来的。
    # 对读者有用：知道这份解析是什么时候做的、针对哪种题型。）
    _sub = " · ".join(x for x in (str(data.get("date") or "").strip(),
                                  _inline(data.get("question_type") or "").strip()) if x)
    if _sub:
        out.append(f'<div class="meta">{_sub}</div>')
    # 文本层分析
    s = data.get("summary", {})
    if s:
        out.append('<h2>一、文本层分析</h2>')
        if s.get("theme"):
            out.append(f'<p><b>主题：</b>{_inline(s["theme"])}</p>')
        if s.get("flow"):
            out.append(f'<div class="flow">🧭 <b>对象流动链：</b>{_inline(s["flow"])}</div>')
        if s.get("backbone"):
            out.append(f'<p><b>主干/枝干：</b>{_inline(s["backbone"])}</p>')
        if s.get("level_map"):
            out.append(f'<p><b>信息层级：</b>{_inline(s["level_map"])}</p>')
        if s.get("register"):
            out.append(f'<p><b>语域/文体：</b>{_inline(s["register"])}</p>')
        # 长难句（全文层位置：模板 `_渲染说明` 声明；题内另有一个位置，两处都收）
        _sk2 = _stuck_html(s.get("stuck_sentences"))
        if _sk2:
            out.append(_sk2)
    # 段落层（**5 件套**：英文原文 / 中文译文 / 段旨 badge / 段意概括 / 段间关系）
    # 契约容忍多种写法——三个零记忆冷启动实测里，agent 各自发明了不同结构
    # （塞进 functions 字符串 / 加 paragraph_notes / 直接自拼 HTML），故这里统一归一化。
    para_blocks = _paragraph_blocks(data)
    if para_blocks:
        out.append('<h2>二、原文结构与功能</h2>')
        for bi, blk in enumerate(para_blocks, 1):
            if not blk.get("function"):
                missing_func.append(bi)
            out.append(_para_html(blk))
    # 逐题
    qs = data.get("questions", [])
    if qs:
        out.append(f'<h2>三、逐题分析（{len(qs)} 题）</h2>')
        for i, q in enumerate(qs):
            out.append(f'<div class="q"><div class="qn">第 {i+1} 题</div>')
            out.append(f'<p>{esc(q.get("q",""))}</p>')
            # 选项原文（可选字段；给了才渲染）——第十二轮：学生在页面上要能**自行复核干扰项**，
            # 否则「干扰项为什么错」这段读者看不到选项本身，只能回去翻卷子。
            opts = _norm_options(q.get("options") or q.get("选项"))
            if opts:
                out.append('<div class="opts">' + "".join(
                    f'<div class="opt"><span class="opt-k">{esc(k)}</span>'
                    f'<span class="opt-t">{esc(t)}</span></div>' for k, t in opts) + '</div>')
            else:
                missing_opts.append(i + 1)
            out.append(f'<span class="ans">答案：{esc(q.get("answer",""))}</span>')
            # why 支持换行（第二十轮统一）：同一渲染器里 takeaway 早已 `.replace('\n','<br>')`，
            # 而 why 没有 → 分段写的 why 在页面上被折叠成一整段。
            # 「同类字段的同类处理要一致」——不一致会让写的人白费格式，读的人看不出层次。
            out.append(f'<div class="why">💡 {_inline(q.get("why","")).replace(chr(10), "<br>")}</div>')
            # 长难句（题内位置：SKILL.md「归入该题解析的推理段，不单开一节」）
            _sk = _stuck_html(q.get("stuck_sentences") or q.get("长难句"))
            if _sk:
                out.append(_sk)
            # 使用者自述（第二十轮补：**模板声明了、渲染器却不读**）
            #
            # ★ 由来：ZCode（外部工具）冷启动验收时主动报的一处落差 ——
            #   `references/templates/analysis-result.template.json` 里写着
            #   `user_wrong_choice` / `user_thinking`，但渲染器一次都不读、SKILL.md 契约表也没列。
            #   后果很具体：**用户自己「当时为什么选错」的原话，在交付页面上看不到** ——
            #   而那正是错题归因最核心的信息（SKILL.md 自己写着「喂错题时给三样最有效：
            #   ①原文 ②哪题错+正确答案 ③你当时为什么选错」）。
            #   填了字段却没人读 = 读者以为填错了。**模板比契约多列字段，比契约少列字段一样坏。**
            # （对照第八轮的镜像：契约多列字段而渲染器不读 → 静默丢段旨。）
            uwc = str(q.get("user_wrong_choice") or q.get("用户错选") or "").strip()
            uth = str(q.get("user_thinking") or q.get("用户思路") or "").strip()
            if uwc or uth:
                parts = []
                if uwc:
                    parts.append(f'你当时选的是 <b>{esc(uwc)}</b>')
                if uth:
                    parts.append(f'你的思路：{_inline(uth).replace(chr(10), "<br>")}')
                out.append('<div class="mine">🗣 ' + '　'.join(parts) + '</div>')
            cards = [c.get("id","") if isinstance(c, dict) else c for c in q.get("cards", [])]
            uses = {u.get("id",""): u.get("use","") for u in q.get("card_uses", []) if isinstance(u, dict)}
            if cards:
                out.append('<div class="cards">📌 依据卡（点开看内容）：</div>')
                for ci, cid in enumerate(cards):
                    uid = f'q{i}-{ci}'
                    use = uses.get(cid, "")
                    cname = ""
                    f = resolve_card(cid)
                    if f:
                        ct = cname or _card_title(f)
                        label_txt = f'{cid} {ct}' if ct else cid
                        body = md_to_html(strip_source(f.read_text(encoding='utf-8')))
                        if use:
                            out.append(f'<details class="cnote"><summary>📌 {esc(label_txt)}</summary><div class="cnote-body">'
                                       f'<input class="tabr ca" type="radio" name="{uid}" id="{uid}a" checked>'
                                       f'<label class="tablabel la" for="{uid}a">🎯 本题运用</label>'
                                       f'<input class="tabr cb" type="radio" name="{uid}" id="{uid}b">'
                                       f'<label class="tablabel lb" for="{uid}b">📖 知识原理</label>'
                                       f'<div class="pane pane-a">{_inline(use).replace(chr(10), "<br>")}</div>'
                                       f'<div class="pane pane-b">{body}</div>'
                                       f'</div></details>')
                        else:
                            out.append(f'<details class="cnote"><summary>📌 {esc(label_txt)}</summary><div class="cnote-body">{body}</div></details>')
                    else:
                        out.append(f'<div class="cnote" style="padding:8px 14px">📌 {esc(cid)}（未找到卡文件）</div>')
            apq = q.get("anti_patterns") or []
            if apq:
                out.append(aps.hint(apq, AP_INDEX))
            for w in q.get("wrong_options", []):
                out.append(f'<div class="wrong">✗ {esc(w.get("opt",""))} — {_inline(w.get("reason",""))}</div>')
            # 缺口栏 + 可迁移原则（**逐题必填**，第十一轮 L3-1）
            #
            # 为什么在这里：SKILL.md 写着「▮缺口栏 + 🎯可迁移原则（逐题必填）」，
            #   且明说「缺口栏是最值钱的产出」——但这条原先**只做在案例脚本里**，
            #   通用交付管线压根不承载 → 走通用管线的交付，缺口只能折进 why，机器不可校验。
            #   这是**同一个洞的第二次**（上一次是反模式层只做在案例脚本里，第六轮冷启动抓到）。
            # 取值顺序照「两种读者」原则：agent 写的中文键也认。
            gap = (q.get("gap") or q.get("缺口") or "").strip()
            transfer = (q.get("transfer") or q.get("可迁移原则") or q.get("transferable") or "").strip()
            if gap or transfer:
                # 缺口「无则写 无」是规范用词，空值渲染成「无」而不是空行
                out.append(f'<div class="gap">▮缺口：{_inline(gap or "无")}</div>')
                if transfer:
                    out.append(f'<div class="note">🎯 可迁移原则：{_inline(transfer)}</div>')
            else:
                missing_gap.append(i + 1)
            out.append('</div>')
    # 反模式层（**条件触发**：不命中则不输出，普通解析不多一个元素）
    ap_ids, ap_notes, ap_src = aps.resolve(data, AP_INDEX)
    ap_html = aps.layer(ap_ids, AP_INDEX, ap_notes, source=ap_src)
    if ap_html:
        # ⚠️ 必须带自己的标题 + 编号（第十二轮 L4 实测发现）：
        #   复盘编号在反模式层出现时会顺延到「五」（第八轮定），这本身对；
        #   但当时**只让了编号、没给这一层加标题** → 学生看到的是「一、二、三、五」，**跳号**。
        #   L4 实测（零记忆 agent 真做一套题）当场撞见：页面里找不到「四」。
        #   修法：层自带标题，编号链条完整。
        out.append('<h2>四、反模式层：这次暴露的问题</h2>')
        out.append(ap_html)
    # 复盘（编号随反模式层是否出现而顺延）
    r = data.get("review", {})
    if r:
        out.append('<h2>%s、复盘</h2>' % ('五' if ap_html else '四'))
        if r.get("error_pattern"):
            # 复盘前缀随**场景**变化（第十一轮 L3-2）——与反模式条幅同一套做法：
            #   声明了就用声明的标签；未声明用**中性文案**，脚本不替使用者假定「这是错题」。
            # 由来：L3 反例输入没有错题，输出里却写死「**错题归因**：」——前缀声称有错题，
            #   而本次没有。这与第六轮修过的「条幅误归因」是同一类病（硬编码文案 + 场景会变），
            #   **当时只修了条幅那一处，复盘前缀漏了**。
            label = REVIEW_LABELS.get((r.get("kind") or r.get("scenario") or "").strip(),
                                      REVIEW_LABELS["__neutral__"])
            out.append(f'<p><b>{label}</b>{_inline(r["error_pattern"])}</p>')
        if r.get("takeaway"):
            out.append('<div class="take">🎯 <b>可迁移原则：</b><br>' + _inline(r["takeaway"]).replace('\n', '<br>') + '</div>')
        # 双通道验证（第二十轮补：**模板声明了、渲染器也不读** —— 与 user_thinking 同批发现）
        #
        # ★ 由来：ZCode（外部工具）冷启动验收时报的「落差」指向自述字段，
        #   顺着模板逐字段核下去，发现 `review.dual_channel` **同样是只进 JSON、不进页面**。
        #   而它是 A032（双通道验证）—— 这个 skill 被反复称为「考研主力卡」的核心方法论：
        #   局部通道结论 / 整体通道结论 / 是否同答。**方法论的落点不显示，等于没交付。**
        # 判据：模板里的字段分三类 —— 给读者看的（必须渲染）／给脚本用的（不必渲染，但要在
        #   模板的 `_渲染说明` 里写明归宿）／给别的脚本用的。**「填了却没人读」必须能一眼看出来。**
        dc = str(r.get("dual_channel") or "").strip()
        if dc:
            out.append('<div class="dual">🔀 <b>双通道验证：</b><br>'
                       + _inline(dc).replace(chr(10), '<br>') + '</div>')
    # 追问提示条（每次交付必带）
    out.append('<div style="margin-top:28px;background:#f0f4ff;border:1px solid #d0e2ff;border-radius:10px;padding:12px 16px;font-size:13px;color:#1f2328">💬 <b>看不懂的尽管问。</b>以上任何术语、原理、判断依据，都可以拿去追问 AI——比如"这段怎么概括出来的""这个干扰项怎么构造的"。不懂就问，问到底都行。</div>')
    # 评分提示（2026-09-02：每次交付必带，放最后）
    out.append('<div style="margin-top:12px;background:#fff8e6;border:1px solid #f0dfa8;border-radius:10px;padding:12px 16px;font-size:13px;color:#1f2328">⭐ <b>给这次解析打个分。</b>一共 5 颗星，你觉得值几颗？直接回复 AI「X 星」就行——不满意的地方也欢迎说，说了才能改。</div>')
    out.append('</body></html>')
    if missing_gap:
        # 不静默：规范说这两项逐题必填，缺了要让**跑管线的人**看见
        # （但不往学生看的页面上塞占位符——交付物保持干净，合规性由门禁与告警守）
        print('[warn] 第 %s 题未提供「缺口 / 可迁移原则」——规范为逐题必填，'
              '请补 questions[].gap 与 questions[].transfer' % missing_gap, file=sys.stderr)
    if missing_func:
        # 第十二轮 P4：与上面那条**口径对齐**——「必填项缺字段」两类都要吭声。
        # 原先只有 gap 会告警，段旨缺了静默丢（写法 C 少给 function → 4/5，无一字提示）。
        print('[warn] 第 %s 段未提供「段旨（function）」——规范为该字段必填，'
              '请补 paragraph_notes[].function（或 functions[].段旨）' % missing_func, file=sys.stderr)
    if missing_opts:
        # 第十二轮：**提示级**（不是必填）——但是要说，否则「干扰项为什么错」这段
        # 读者看不到选项本身，只能回去翻卷子，就没法自己复核。
        print('[tip] 第 %s 题未提供「选项原文（options）」——页面里「干扰项为什么错」将无选项可对照，'
              '学生无法在页面上自行复核。建议补 questions[].options（三种写法都认，见 docstring）'
              % missing_opts, file=sys.stderr)
    return '\n'.join(out)

def main():
    if len(sys.argv) < 2:
        print('用法: python analysis_to_html.py <分析结果.json> [-o 输出.html]')
        return 1
    src = pathlib.Path(sys.argv[1])
    data = json.loads(src.read_text(encoding='utf-8'))
    out = BASE / '..' / 'dist' / (src.stem + '.html')
    if '-o' in sys.argv:
        out = pathlib.Path(sys.argv[sys.argv.index('-o') + 1])
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(build(data), encoding='utf-8')
    print(f'[OK] 已生成: {out} ({out.stat().st_size/1024:.1f} KB)')
    return 0

if __name__ == '__main__':
    sys.exit(main())
