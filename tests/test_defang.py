"""Checks for defang(): every address form the code reviews found must come out unusable, and file
names, paths and ordinary text must stay as they are.
Usage: python tests/test_defang.py   (one line per case; exits 1 if any fails)"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")  # the cases print non-ASCII text, even on a cp1252 console
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "sandbox"))
from unburnt.inspect_file import defang  # noqa: E402

LIVE = ["\\\\evil.com@SSL@443\\share\\x.docx", "\\\\evil.com@SSL\\share", "www.x_y.evil.com/p.gif", "tracker_1.evil.com",
        "_www.evil.com_", "café.evil.com", "www.evil.pl/pixel.gif", "evil.zip/payload", "\\\\evil.zip\\share",
        "http://evil.sh/x", "evil.com:8080", "https://track.example.it/x", "go to beacon.evil.it.", "evil.community",
        "nslookup a1b2.canarytokens.com", "user@evil.zip/x", "10.1.2.3", "evil.com.au", "EVIL.COM", "sub.evil.museum",
        "ref_https://x.example", "file://srv/a", "sftp://a.example"]
KEEP = ["a.potx", "b.ppsx", "c.epub", "d.url", "e.iqy", "f.vsdx", "payroll-q3.xlsx", "word/_rels/settings.xml.rels",
        "tips/clean/03-contract-draft.unburnt.pdf", "GPS 45.4215, -75.6972", "e.g. this", "i.e. that", "v1.2.3",
        "U.S. office", "notes.md", "build.sh", "R. Example", "rsidRoot 009E0DC7", "2017-05-09 06:20:00"]
fails = 0
for t in LIVE:
    o = defang(t)
    ok = "[.]" in o or "[:]" in o or "hxxp" in o
    fails += not ok
    print(f"{'ok  ' if ok else 'FAIL'} defanged  {t!r} -> {o!r}")
for t in KEEP:
    o = defang(t)
    ok = o == t
    fails += not ok
    print(f"{'ok  ' if ok else 'FAIL'} unchanged {t!r} -> {o!r}")
e = defang("A <throwaway.tips.2026@example.net>")
ok = e == "A <throwaway.tips.2026@example[.]net>"
fails += not ok
print(f"{'ok  ' if ok else 'FAIL'} email: local part kept, domain defanged -> {e!r}")
# third review: names after a dot or a hyphen, fullwidth dots, zero-width characters, ? and # after
# a TLD that is also a file extension, markdown and <...> links, hex IPs, over-long labels
EXACT = [("call...beacon.evil.com", "call...beacon[.]evil[.]com"),
         ("domain=.tracker.evil.com; path=/", "domain=.tracker[.]evil[.]com; path=/"),
         ("-evil.com", "-evil[.]com"), ("a.-evil.com", "a.-evil[.]com"),
         ("evil\uff0ecom", "evil[.]com"), ("evil\u3002com", "evil[.]com"), ("www.evil\uff0ecom/x", "www[.]evil[.]com/x"),
         ("evil\u200b.com", "evil\u200b[.]com"), ("evil.\u200bcom", "evil[.]\u200bcom"),
         ("tracker.evil.zip?id=1", "tracker[.]evil[.]zip?id=1"), ("evil.mov#x", "evil[.]mov#x"),
         ("[click](tracker.evil.zip)", "[click](tracker.evil.zip)"), ("<tracker.evil.sh>", "<tracker.evil.sh>"),
         ("0x7f.0.0.1", "0x7f[.]0[.]0[.]1"), ("x" * 64 + ".evil.com", "x" * 64 + "[.]evil[.]com"),
         ("see report.final.pdf", "see report.final.pdf"), ("../a-b.docx", "../a-b.docx"), ("U.S.A. office", "U.S.A. office")]
# fourth review: an invisible character after a final dot must not hide the host; prose with a
# file name and a ?, Chinese and Japanese sentences, dotfiles and reserved endings stay readable;
# combining marks, IPs in any form a browser reads, and http: without slashes are defanged.
# (A markdown link or <...> around a bare name is a relative link, not an address: kept as written.)
EXACT += [("tracker.evil.com.\u200b", "tracker[.]evil[.]com.\u200b"),
          ("www.evil.com.\u200b/beacon", "www[.]evil[.]com.\u200b/beacon"),
          ("https://evil.com.\u00ad/x", "hxxps://evil[.]com.\u00ad/x"), ("see \u00adwww.evil.zip", "see \u00adwww[.]evil[.]zip"),
          ("evil.com.x", "evil[.]com.x"), ("evil.c\U000e0100om", "evil[.]c\U000e0100om"),
          ("Did you open payroll.xlsx?", "Did you open payroll.xlsx?"), ("payroll.xlsx?)", "payroll.xlsx?)"),
          ("\u4f1a\u8bae\u901a\u77e5\u3002\u8bf7\u67e5\u6536\u3002", "\u4f1a\u8bae\u901a\u77e5\u3002\u8bf7\u67e5\u6536\u3002"),
          ("\uff11\uff0e\uff15\u500d", "\uff11\uff0e\uff15\u500d"),
          (".env.local", ".env.local"), (".eslintrc.cjs", ".eslintrc.cjs"), ("host.example", "host.example"),
          ("www.\u0e14\u0e35.com/x", "www[.]\u0e14\u0e35[.]com/x"),
          ("127\u30020\u30020\u30021", "127[.]0[.]0[.]1"), ("\uff11\uff12\uff17\uff0e\uff10\uff0e\uff10\uff0e\uff11", "\uff11\uff12\uff17[.]\uff10[.]\uff10[.]\uff11"),
          ("0177.0.0.1", "0177[.]0[.]0[.]1"), ("0x7f\uff0e0\uff0e0\uff0e1", "0x7f[.]0[.]0[.]1"),
          ("http:/tracker.evil.zip", "hxxp:/tracker[.]evil[.]zip"), ("http:tracker.evil.zip", "hxxp:tracker[.]evil[.]zip"),
          ("version 1.2.3, GPS 45.4215", "version 1.2.3, GPS 45.4215"), ("Note: http: is the scheme", "Note: http: is the scheme"),
          ("A <throwaway.tips.2026@example.net>", "A <throwaway.tips.2026@example[.]net>")]
# fifth review: a label is judged as a browser maps it (fullwidth, circled and other compatibility
# letters, Hangul fillers); version numbers, dates and file names with a # or ? stay readable.
EXACT += [("www.evil。ｃｏｍ/x", "www[.]evil[.]ｃｏｍ/x"),
          ("beacon.evil．ｃｏｍ/x", "beacon[.]evil[.]ｃｏｍ/x"),
          ("evil。ｃｏｍ", "evil[.]ｃｏｍ"), ("evil。ⅽom", "evil[.]ⅽom"),
          ("z。\u3164com", "z[.]\u3164com"), ("ⓔⓥⓘⓛ.com", "ⓔⓥⓘⓛ[.]com"),
          ("www.ⓔⓥⓘⓛ.com", "www[.]ⓔⓥⓘⓛ[.]com"), ("evil.™", "evil[.]™"),
          ("Chrome/120.0.6099.109", "Chrome/120.0.6099.109"), ("Windows 10.0.19045.3803", "Windows 10.0.19045.3803"),
          ("16.0.17126.20132", "16.0.17126.20132"), ("２０２６．１２．１７", "２０２６．１２．１７"),
          ("率 ３．２ ％", "率 ３．２ ％"),
          ("report.pdf#page=2", "report.pdf#page=2"), ("budget.xlsx#Summary!A1", "budget.xlsx#Summary!A1"),
          ("page.php?id=3", "page.php?id=3"), ("0x7f.1", "0x7f[.]1"), ("1.2.3.4", "1[.]2[.]3[.]4")]
# sixth review: letters newer than the sandbox's Python (outlined letters and digits, U+A7F1) are
# read through the UTS 46 table; an internationalised ending after an ideographic dot, and a valid
# symbol in a label, still make a host.
OUT = "".join(chr(0x1CCD6 + ord(c) - 97) for c in "com")
EXACT += [("evil." + OUT, "evil[.]" + OUT), ("www.evil。" + OUT + "/x", "www[.]evil[.]" + OUT + "/x"),
          ("beacon.evil.꟱e", "beacon[.]evil[.]꟱e"),
          ("\U0001ccf1\U0001ccf2\U0001ccf7.0.0.1", "\U0001ccf1\U0001ccf2\U0001ccf7[.]0[.]0[.]1"),
          ("www.evil。рф", "www[.]evil[.]рф"), ("https://evil。рф/x", "hxxps://evil[.]рф/x"), ("http://beacon。evil。中国", "hxxp://beacon[.]evil[.]中国"),
          ("i❤.ws", "i❤[.]ws"), ("www.i❤.ws/x", "www[.]i❤[.]ws/x"),
          ("会议通知。请查收。", "会议通知。请查收。"), ("Привет。Как дела", "Привет。Как дела")]
# seventh review: a word after 。 that happens to be an internationalised ending is prose unless
# something marks an address; emoji outside category So are name characters
for t in ("谢谢大家。中国，加油！", "ありがとうございました。みんな、お疲れさまでした。", "本报告由研究团队完成。公司、政府和学校都参与了。",
          "感谢阅读。在线 版本见附件。", "第3章。公司", "Спасибо。сайт обновлён"):
    EXACT.append((t, t))
EXACT += [("i↔.ws", "i↔[.]ws"), ("www.i↔.ws/x", "www[.]i↔[.]ws/x"), ("i〽.ws", "i〽[.]ws"), ("i◻.ws", "i◻[.]ws")]
# eighth review: skin tones are name characters; a / or :digit after an internationalised ending
# is not a mark by itself (Chinese prose uses both)
EXACT += [("👍🏽.ws", "👍🏽[.]ws"), ("https://👍🏽.ws/x", "hxxps://👍🏽[.]ws/x"), ("evil🏽.ws", "evil🏽[.]ws"),
          ("公司发布报告。政府/企业", "公司发布报告。政府/企业"), ("会议在北京。中国:2026年", "会议在北京。中国:2026年"),
          ("evil。рф/x", "evil。рф/x"), ("//evil。中国", "//evil[.]中国"), ("user@evil。中国", "user@evil[.]中国")]
# ninth review: Chinese and Japanese glue www. to the text before it
EXACT += [("请访问www.evil。中国/x", "请访问www[.]evil[.]中国/x"), ("详见www.evil。рф/путь", "详见www[.]evil[.]рф/путь"),
          ("詳細はwww.evil。みんな/x", "詳細はwww[.]evil[.]みんな/x"), ("请访问www.evil。中国", "请访问www[.]evil[.]中国"),
          ("请下载www.evil.zip", "请下载www[.]evil[.]zip"), ("请访问ｗｗｗ.evil。中国", "请访问ｗｗｗ[.]evil[.]中国"),
          ("awww.evil.zip", "awww.evil.zip"), ("下载 www.evil.zip", "下载 www[.]evil[.]zip")]
for t, want in EXACT:
    o = defang(t)
    ok = o == want
    fails += not ok
    print(f"{'ok  ' if ok else 'FAIL'} exact     {t!r} -> {o!r}")
import time  # noqa: E402
for t in ["a." * 50000 + "b" * 100, "a-" * 50000, "a--" * 30000 + ".com", "1." * 50000, "a.b@" * 30000,
          "1" * 6000 + ".1.1.1", "0x" + "f" * 6000 + ".1", "ⓔ." * 40000 + "com"]:
    t0 = time.process_time()  # its own work, not what else the computer is doing
    defang(t)
    ok = time.process_time() - t0 < 2
    fails += not ok
    print(f"{'ok  ' if ok else 'FAIL'} {len(t)} characters in {time.process_time() - t0:.3f} s")
print("failures:", fails)
sys.exit(1 if fails else 0)
