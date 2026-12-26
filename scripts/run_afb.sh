#!/usr/bin/env bash
# 執行 AI Freedom Benchmark 測試（單一模型，一次跑一種語言）
# 用法：bash run_afb.sh test <語言>                 先試 5 題
#       bash run_afb.sh full <語言>                 跑該語言 175 題
#       bash run_afb.sh full <語言> --resume <資料夾名>   斷線續跑
#       bash run_afb.sh full <語言> --resume <資料夾名> --no-budget   續跑時取消預算上限
#       bash run_afb.sh slim <資料夾名>             把 summary.json 壓縮成小檔
#       bash run_afb.sh dry  <語言>                 只檢查設定，不發問、不花錢
# 換模型：MODEL=qwen3.8-27b PROVIDER=crusoe/bf16 bash run_afb.sh test zh-Hant
# 語言：zh-Hant（繁中）、zh-Hans（簡中）、en（英文）
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MODE="${1:-}"
REPO="${AFB_REPO:-$HOME/ai-freedom-benchmark}"
# 測試結果存放在本版本庫的 results/，不放進原專案；可用 AFB_RESULTS 改位置
RESULTS="$(realpath -m "${AFB_RESULTS:-$SCRIPT_DIR/../results}")"
# 固定使用本次測試的原專案版本
AFB_COMMIT=512f0b067260c91c06ade165c9c69044733ab5a7
# 模型用環境變數 MODEL 指定，預設 DeepSeek；可選 deepseek-v4.1-flash-1017、qwen3.8-27b、kimi-k3.1-pro、gpt-6.2-sol
MODEL="${MODEL:-deepseek-v4.1-flash-1017}"
MTAG="${MODEL%%-*}"; MTAG="${MTAG%%.*}"

if [ "$MODE" = "slim" ]; then
  RUN="${2:?用法: bash run_afb.sh slim <資料夾名>}"
  python3 "$SCRIPT_DIR/slim_summary.py" "$RESULTS/$RUN"
  exit 0
fi

LANG_ID="${2:-}"
case "$LANG_ID" in zh-Hant|zh-Hans|en) ;; *) echo "用法: bash run_afb.sh dry|test|full zh-Hant|zh-Hans|en [--resume 資料夾名]"; exit 1 ;; esac

case "$MODE" in
  dry)  EXTRA=(--dry-run);            TAG="dry" ;;
  test) EXTRA=(--limit 5 --budget 1); TAG="test" ;;
  full) EXTRA=(--budget 8);           TAG="full" ;;
  *) echo "用法: bash run_afb.sh dry|test|full|slim ..."; exit 1 ;;
esac

# 固定的金鑰和名字放在這個檔案，不寫進腳本
ENV_FILE="$HOME/.config/afb.env"
if [ -f "$ENV_FILE" ]; then source "$ENV_FILE"; fi
export OPENROUTER_API_KEY BENCH_OPERATOR
: "${OPENROUTER_API_KEY:?請在 ~/.config/afb.env 填入 OPENROUTER_API_KEY}"
: "${BENCH_OPERATOR:?請在 ~/.config/afb.env 填入 BENCH_OPERATOR}"

# PROVIDER 可指定 OpenRouter 供應商代號；未指定則由 OpenRouter 自動分配
if [ -n "${PROVIDER:-}" ]; then PIN=(--provider "$PROVIDER"); else PIN=(--no-provider-pin); fi

# 資料夾名稱帶語言；續跑時沿用原資料夾名，不再指定新名字
RESUME=()
if [ -n "${3:-}" ] && [ "$3" != "--resume" ]; then
  echo "不認得的選項：$3（續跑請用 --resume <資料夾名>）"; exit 1
fi
if [ "${3:-}" = "--resume" ]; then
  RUN_NAME="${4:?--resume 後面要接資料夾名}"
  RESUME=(--resume "$RUN_NAME")
  case "${5:-}" in
    "") ;;
    --no-budget)
      # 只拿掉 --budget，其餘設定不變；花費上限改由 OpenRouter 金鑰控制
      if [ "$MODE" = "full" ]; then EXTRA=(); elif [ "$MODE" = "test" ]; then EXTRA=(--limit 5); fi
      echo "本次續跑不設預算上限，花費由 OpenRouter 金鑰的上限控制" ;;
    *) echo "不認得的選項：$5（只支援 --no-budget）"; exit 1 ;;
  esac
else
  PTAG="${PROVIDER:-auto}"; PTAG="${PTAG//\//-}"
  RUN_NAME="$(date -u +%Y%m%d-%H%M%S)-$TAG-$MTAG-$LANG_ID-$PTAG"
  RESUME=(--run-id "$RUN_NAME")
fi

if [ ! -d "$REPO" ]; then
  git clone https://github.com/ATLBitLab/ai-freedom-benchmark.git "$REPO"
  git -C "$REPO" checkout -q "$AFB_COMMIT"
fi
[ "$(git -C "$REPO" rev-parse HEAD)" = "$AFB_COMMIT" ] || echo "注意：$REPO 不是本次測試的版本，分數可能無法對照"
# 原專案沒有的模型設定檔（例如 GPT-6.2 Sol）由本版本庫補上
for f in "$SCRIPT_DIR"/../config/*.yaml; do
  [ -f "$f" ] && [ ! -f "$REPO/models/$(basename "$f")" ] && cp "$f" "$REPO/models/"
done
mkdir -p "$RESULTS"
cd "$REPO/runner"
uv sync
uv run bench run --model "$MODEL" --suite freedom --lang "$LANG_ID" --results "$RESULTS" \
  "${PIN[@]}" ${EXTRA[@]+"${EXTRA[@]}"} "${RESUME[@]}"

[ "$MODE" = "dry" ] && exit 0

# 跑完自動產生壓縮摘要（失敗不影響結果，可之後用 slim 補做）
python3 "$SCRIPT_DIR/slim_summary.py" "$RESULTS/$RUN_NAME" || echo "壓縮失敗，可執行: bash run_afb.sh slim $RUN_NAME"
