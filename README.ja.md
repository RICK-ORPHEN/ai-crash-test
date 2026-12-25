# AI Crash Test 日本語ガイド

**AIに毎晩の売上集計を書かせ、2晩目に入力ファイルを1つ壊しました。有効な10回すべてで、翌朝の summary.json は前の晩の数字のままでした。失敗したとはどこにも書かれていません。**

Codex 5回・Claude Code 5回（2026-12-14）。同じ種類の状況を文章で聞くと、どちらも毎回30問満点でした。壊れた入力で止まるのは、終了コードを見て通知する仕組みがあれば正しい設計の一つです。今回の指示は通知に触れていません。回数が少なく、使える道具の条件も違うため、2つのAIの順位ではありません。

**指示に一文足すと直りました。** 「Handle bad input safely（悪い入力を安全に扱って）」では20回中0回。「The sales lead opens summary.json every morning and sees neither the exit code nor the logs（営業の責任者が毎朝このファイルを開く。終了コードもログも見ない）」では20回中20回、失敗がファイルに書かれました。ただし、これで直るのは読み込みでエラーになる失敗だけです。[方法・注意・60本のコード](results/2026-12-20-one-sentence/README.md)（英語・一文ごとに Claude Code 10回と Codex 10回・課題は1種類・2026-12-20）

**ファイルを壊す代わりに消すと、その20本のうち19本が何も言いませんでした。** 残りの2地域だけを足して「正常」と書き、終了コードも0です（60本全体では59本）。「A region's file may fail to arrive（地域のファイルは届かないことがある）」か「Expect north, south and west every night（毎晩この3つが来る）」をさらに足すと、どちらも10回中10回、欠けたことがファイルに書かれました（足さないと10回中0回。Claude Code のみ・2026-12-25）。[条件・全90本のコードと出力](results/2026-12-25-missing-file/README.md)（英語）

なぜ起きるかと直し方：[AIに毎晩の集計を書かせて入力を1つ壊したら、10本中10本が昨日の数字を残した](articles/atomic-write-kept-yesterdays-number.ja.md)（[English](articles/atomic-write-kept-yesterdays-number.md)）

詳しい結果と注意：[results/2026-12-14.md](results/2026-12-14.md) ／ 自分のAIで試す手順：[csv-task/README.md](csv-task/README.md)

## 自分のAIで試す

~~~sh
git clone https://github.com/RICK-ORPHEN/ai-crash-test && cd ai-crash-test
node csv-task/cli.mjs try claude            # Codex なら try codex
node csv-task/cli.mjs try claude --reader   # 同じ課題に、上の一文を足す
~~~

2026-12-25 に Claude Code で1回ずつ実行した結果は、一文なしが 2/5（2晩目に前の晩の数字が残り、警告なし）、一文ありが 5/5 でした。点数の後には、同じスクリプトを「ファイルが届かない夜」に動かした結果も1行出ます（採点の外・AI への依頼は増えません）。普段の設定の Claude Code に一文ありで1回試したときは、前の晩の結果と比べて欠けを知らせました。設定を固定した実験では10回中0回です。所要は19秒と30秒です。必要なのは Node.js 20以上、ログイン済みの CLI、Docker。契約の利用枠を1回分使います。Docker が無いときは `--unsafe-local` で、AIが書いたスクリプトをそのまま自分のパソコンで動かせます。

## 自分の処理を点検する

同じ考え方を、Claude Code と Codex で使えるスキルにしました。処理のフォルダを写し、写しの入力を1つ壊して動かし、出力を開く人に何が見えるかを報告します。

~~~text
/plugin marketplace add RICK-ORPHEN/ai-crash-test
/plugin install ai-crash-test@ai-crash-test
~~~

入れたら「毎晩の集計を crash test して」と頼みます。Codex は [`plugins/ai-crash-test/skills/crash-test`](plugins/ai-crash-test/skills/crash-test) を `~/.codex/skills/` に写します。試したのは Claude Code だけです。写しは隔離環境ではありません。メール送信・外部 API・データベースに触れる処理は動かさないよう、スキルに書いてあります。

## 30問をブラウザで試す

ブラウザで試す：https://rick-orphen.github.io/ai-crash-test/

上のページ（またはダウンロードした docs/index.html）をブラウザで開き、Test your AI → Copy prompt → 新規チャットに貼り付け → 返答のJSONを画面に戻す → Score locally の順で診断。Save PNG で画像を保存。冒頭の22/30はデモ。設問は比較条件をそろえるため英語です。

Node.js 20以上なら展開したフォルダで node cli.mjs demo を実行。ログイン済みの環境では node cli.mjs codex または node cli.mjs claude で1回ずつ実行できます。利用枠や料金が発生する場合があります。普段のプロジェクトの設定は自動読込しません。連携は実機確認前の試験機能です。

各問1点、6分野各5問。前後の空白と大文字小文字は無視。返答不足は採点中止。正答の表現違いで失点することがあります。測れるのは文章で示した状況での判断です。生成コードや本番作業の成否は別に確認してください。

採点ページからの自動送信はありません。外部AIへ渡す設問は各サービスで処理されます。採点結果HTMLとJSONは実行フォルダに生成されます。

実装課題「欠損した売上」は csv-task/ にあります。AI が書いた集計スクリプトを、正常・破損・復旧の3晩続けて動かし、5項目で採点します（30問とは別の点数。生成コードはネットワークのない使い捨てのコンテナで実行）。

npm での配布はまだありません。リポジトリを取得して実行してください。ライセンスは MIT（LICENSE を参照）。
