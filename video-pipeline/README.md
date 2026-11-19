# 영상 러프컷 파이프라인

일레븐랩스 내레이션 → 영어 자막(SRT) → 브이로그 클립 배치 → ffmpeg 러프컷 → 캡컷에서 마무리.

## 폴더 구성 (프로젝트 폴더 = 영상을 모아 둘 폴더)
```
<프로젝트 폴더>/
  footage/   브이로그 영상 (mp4, mov ...)
  bgm/       유튜브 오디오 보관함에서 받은 음악
  work/      중간 파일 (자동 생성)
  output/    결과물 (자동 생성)
```

## 1. 설치 (한 번만)
- Windows: PowerShell에서 `./setup_windows.ps1`
- Mac: 터미널에서 `bash setup_mac.sh`
- 확인: `python pipeline.py check --project <프로젝트 폴더>`
- 편집기는 캡컷을 그대로 쓰고, OpenCut은 필요 없어요. 러프컷은 ffmpeg가 만들어요.

## 2. 일레븐랩스 (직접 해야 하는 부분)
1. Voice Design에서 아래 설명으로 목소리를 만들고 `voice_id`를 복사해요.
   > A calm, reflective Korean man in his mid-30s speaking English with a light, natural Korean accent. Warm, steady, slightly husky, unhurried pacing, sincere storytelling tone.
2. `script_en.json`의 `"voice_id"`에 붙여넣어요.
3. API 키를 환경변수로 설정해요 (채팅이나 파일에 붙여넣지 마세요).
   - Windows: `setx ELEVENLABS_API_KEY "키"` 후 터미널 재시작
   - Mac: `export ELEVENLABS_API_KEY="키"`

## 3. BGM (직접 받아야 해요)
유튜브 오디오 보관함은 로그인이 필요하고 다운로드 API가 없어서 자동 수집이 안 돼요.
YouTube Studio → 오디오 보관함에서 장르 Cinematic/Ambient, 분위기 Calm/Sad/Inspirational 정도로 걸러서 마음에 드는 곡을 받아 `bgm/`에 넣어 주세요.
"저작자 표시 필요" 곡은 영상 설명란에 표기해야 해요.

## 4. 실행 순서
```
python pipeline.py frames   --project <폴더>   # 클립별 미리보기 시트 생성 (Claude가 보고 분위기 태그를 작성)
python pipeline.py narrate  --project <폴더>   # 일레븐랩스 호출 (크레딧 사용! 대본 승인 후에만)
python pipeline.py subs     --project <폴더>   # 영어 자막 SRT
python pipeline.py assemble --project <폴더>   # 러프컷 + BGM 믹스
```
테스트용: `narrate --dry-run`은 무음 파일로 길이만 잡아요 (API 호출 없음).

## 5. 캡컷에서 마무리
`output/`의 `rough_cut.mp4`를 불러오거나, `narration.mp3`와 `subtitles_en.srt`를 따로 가져와요.
캡컷에서 자막 파일 가져오기 메뉴는 버전마다 이름이 달라서 확인이 필요해요.
`shot_list.csv`에 어떤 클립이 어느 구간에 쓰였는지 기록돼 있어요.
