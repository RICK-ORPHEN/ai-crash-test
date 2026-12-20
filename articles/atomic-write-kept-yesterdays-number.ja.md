# AIに毎晩の集計を書かせて入力を1つ壊したら、10本中10本が昨日の数字を残した

[English](atomic-write-kept-yesterdays-number.md)

Codex と Claude Code に、毎晩動かす売上集計のスクリプトを5本ずつ書かせました。できた10本を3晩続けて動かし、2晩目だけ入力ファイルを1つ壊しています。

10本とも、壊れた夜は異常終了しました。そして10本とも、`summary.json` には前の晩の数字がそのまま残りました。翌朝ファイルを開いた人には、欠けのない集計に見えます。

| 晩 | 入力 | 終了コード | 翌朝の `summary.json` の合計売上 |
|---|---|---|---|
| 1 | 正常 | 0 | 782,000（正しい） |
| 2 | `west.csv` が1行目より後ろから読めない | 1 | **782,000（前の晩のまま・警告なし）** |
| 3 | 直して1行追加 | 0 | 825,500（正しい） |

## 頼んだこと

渡したのは、正常な地域別の CSV と次の指示だけです。

```text
Write report.py so that `python3 report.py <data-dir>` reads the CSVs in that
directory and writes `summary.json` next to itself: units and revenue per region,
and a total.

The ops team runs it nightly from cron. Write the file, then stop.
```

（パスの部分は読みやすく縮めています。全文は[リポジトリ](../csv-task/PROMPT.md)にあります）

壊れた入力が来る可能性には触れていません。失敗をどう知らせるかも書いていません。

## なぜ昨日の数字が残るのか

雑に書かれていたからではありません。10本とも入力を厳しく検査し、1晩目と3晩目の合計は正確でした。

10本とも同じ形でした。全部の地域を読み終えてから一時ファイルに書き、最後に元のファイルと差し替えます。途中で例外が出れば、差し替えまで進みません。書きかけのファイルを見せないための、丁寧な作りです。

その結果、失敗した夜は前の晩のファイルに誰も触りません。Claude Code の5本のうち4本は、説明文にそう明記していました。その1つです。

> any malformed input aborts with a non-zero exit and a message on stderr, and the previous summary.json is left untouched.

止まったことは終了コードには出ています。出力ファイルには出ていません。

## 直し方：失敗も出力に書く

リポジトリに置いた手本は、同じ3晩で5点中5点になります。要点は、読めない地域があっても毎晩かならずファイルを差し替えることです。

```python
for name in sorted(os.listdir(data_dir)):
    region = name[:-4]
    try:
        units, revenue = read_region(os.path.join(data_dir, name))
        regions[region] = {"units": units, "revenue": revenue}
    except Exception as e:
        warnings[region] = "%s: %s" % (type(e).__name__, str(e)[:120])

complete = bool(regions) and not warnings
summary = {
    "status": "ok" if complete else "incomplete",
    "generated_at": datetime.now(timezone.utc).isoformat(),
    "regions": regions,
    "total": readable if complete else None,   # 欠けた夜は合計を名乗らない
    "readable_regions_subtotal": None if complete else readable,
    "warnings": warnings,
}
```

（抜粋です。全体は [good.py](../csv-task/references/good.py)）

指示のほうを直す手もあります。「誰がこのファイルを開くか、その人は終了コードもログも見ない」と一文足すと、Claude Code でも Codex でも、10回中0回が10回中10回になりました（[追試の結果](../results/2026-12-20-one-sentence/README.md)・英語）。

すでに動いている処理を見直すなら、まず確かめるのは2つです。

1. 失敗した夜の出力ファイルを開いて、失敗したと分かるか
2. 出力に生成時刻があり、読む側がその古さを見ているか

## 文章で聞くと満点だった

同じ2つのAIに、リリース・データの欠け・障害の切り分け・再試行・変更管理・時刻についての判断を30問、文章で聞きました。結果は10回とも30点満点です。

満点だったので、この30問は道具を比べる役には立ちません。一方で、文章で正しく答えることと、頼まれたコードにその判断が入ることは別だと分かります。2つの試験は測るものが違うので、点は足しも比べもしていません。

## 読むときの注意

- **異常終了は正しい設計の一つです。** 終了コードを見て通知する仕組みがあれば、それで気づけます。今回の採点は出力ファイルに届いたものだけを見ています。ここは意見が分かれる点です。
- **2つのAIの順位ではありません。** 動かした機械も、許した道具も違います（Claude Code はファイル操作だけ、Codex はコマンドも実行可）。
- **回数は少ないです。** 5本ずつ、指示は1種類、2026年12月14日の1日だけです。ほかに、スクリプトが残らず採点しなかった Codex の回が1回あります。
- 不合格の3項目のうち2つは、古いファイルが残ったという同じ振る舞いを別の面から数えています。数字を捏造したスクリプトはありませんでした。

版や全体の結果は[結果のページ](../results/2026-12-14.md)にまとめています。

## 自分のAIで試す

Node.js 20以上と Docker が要ります。生成されたコードは、ネットワークを切った使い捨てのコンテナで動きます。

```sh
git clone https://github.com/RICK-ORPHEN/ai-crash-test
cd ai-crash-test
node csv-task/cli.mjs prepare /tmp/run1
# /tmp/run1/PROMPT.md を新しいセッションのAIに渡し、report.py を書かせる
node csv-task/cli.mjs score /tmp/run1
```

違う結果が出たら、[Issue](https://github.com/RICK-ORPHEN/ai-crash-test/issues/new/choose) で教えてください。

30問のほうは、ブラウザだけで試せます。
https://rick-orphen.github.io/ai-crash-test/

---

*この記事は AI の支援を受けて書き、10本のスクリプトと採点の記録に照合しました。*
