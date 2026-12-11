#!/bin/zsh
# localhost.run 터널을 붙들고, 주소가 바뀌면 저장소의 server-url.txt를 고쳐 push한다.
# 앱 백엔드는 그 파일에서 지금 주소를 읽는다(계정 없는 터널이라 주소가 때때로 바뀜 · 맥이 잠들면 끊김).
REPO=${0:A:h:h}
PORT=${PROBE_PORT:-8788}
LOG=${PROBE_HOME:?}/tunnel.log
while true; do
  ssh -o StrictHostKeyChecking=accept-new -o ServerAliveInterval=30 -o ServerAliveCountMax=3 -o ExitOnForwardFailure=yes \
      -R 80:localhost:$PORT nokey@localhost.run 2>&1 | while IFS= read -r line; do
    url=$(print -r -- "$line" | grep -oE 'https://[a-z0-9.]+\.lhr\.life' | head -1)
    [[ -z $url ]] && continue
    cur=$(cat $REPO/server-url.txt 2>/dev/null)
    if [[ $url != $cur ]]; then
      print -r -- $url > $REPO/server-url.txt
      git -C $REPO add server-url.txt && git -C $REPO commit -qm "server-url: $url" && git -C $REPO push -q origin main
      print -r -- "$(date '+%m-%d %H:%M:%S') new $url push=$?" >> $LOG
    fi
  done
  print -r -- "$(date '+%m-%d %H:%M:%S') tunnel ended, retry in 10s" >> $LOG
  /bin/sleep 10
done
