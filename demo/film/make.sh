#!/usr/bin/env bash
# 광고 영상(세로 1080×1920, 약 31초)을 처음부터 다시 만든다 — demo/film/README.md 참고.
#   demo/film/make.sh            # 준비물 받기 → 화면 찍기 → 장면 그리기 → mp4 두 벌
# 먼저 예시 데이터가 든 앱을 8147번에 띄워 둔다(README 의 '준비').
set -euo pipefail
cd "$(dirname "$0")"
OUT="${OUT:-out}"
mkdir -p fonts music dark light photos "$OUT"

# 1) 글꼴(SIL OFL) · 음악(CC BY 4.0) — 저장소에는 넣지 않는다
[ -f fonts/Pretendard.woff2 ] || curl -sL -o fonts/Pretendard.woff2 \
  "https://github.com/orioncactus/pretendard/raw/main/packages/pretendard/dist/web/variable/woff2/PretendardVariable.woff2"
[ -f fonts/NotoSerifKR.ttf ] || curl -sL -o fonts/NotoSerifKR.ttf \
  "https://github.com/google/fonts/raw/main/ofl/notoserifkr/NotoSerifKR%5Bwght%5D.ttf"
[ -f music/track.mp3 ] || curl -sL -o music/track.mp3 \
  "https://incompetech.com/music/royalty-free/mp3-royaltyfree/EDM%20Detection%20Mode.mp3"

# 2) 앱 화면(390×844 @3x) — 어두운 테마 · 밝은 테마, 그리고 앱에 실린 샘플 사진 넷
PW="uv run -q --no-project --with playwright python"
for scheme in dark light; do
  $PW capture.py "$scheme" "$scheme"
done
for n in metamorphosis-lamp buckwheat-train demian-cafe gatsby-beach; do
  cp "../../app/data/showcase/photos/$n.jpg" photos/
done

# 3) 장면 그리기(30fps JPEG) → 4) 묶기: 음악 있는 것(공유용) · 소리 없는 것(첫 화면)
rm -rf "$OUT/frames"
$PW render.py "$OUT/frames"
N=$(ls "$OUT/frames" | wc -l | tr -d ' ')
DUR=$(python3 -c "print($N/30)")
FADE=$(python3 -c "print($N/30-1.3)")
START=4.7155   # index.html 의 AUDIO_START 와 같은 값
ffmpeg -v error -y -framerate 30 -i "$OUT/frames/%06d.jpg" -ss "$START" -i music/track.mp3 -t "$DUR" \
  -filter_complex "[1:a]afade=t=in:d=0.05,afade=t=out:st=$FADE:d=1.3[a]" -map 0:v -map "[a]" \
  -c:v libx264 -preset slow -crf 21 -pix_fmt yuv420p -c:a aac -b:a 192k -movflags +faststart "$OUT/haedok-ad-music.mp4"
ffmpeg -v error -y -framerate 30 -i "$OUT/frames/%06d.jpg" -an -vf scale=720:1280:flags=lanczos \
  -c:v libx264 -preset slow -crf 24 -pix_fmt yuv420p -movflags +faststart "$OUT/haedok-ad-silent.mp4"
ffmpeg -v error -y -i "$OUT/frames/000377.jpg" -vf scale=720:1280:flags=lanczos -q:v 3 "$OUT/poster.jpg"
echo "done — $OUT/haedok-ad-music.mp4 · $OUT/haedok-ad-silent.mp4 · $OUT/poster.jpg"
echo "첫 화면에 쓰려면: cp $OUT/haedok-ad-silent.mp4 ../../app/static/demo/haedok-demo.mp4 && cp $OUT/poster.jpg ../../app/static/demo/haedok-demo-poster.jpg"
