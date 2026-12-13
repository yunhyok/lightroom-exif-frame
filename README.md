# Lightroom EXIF Frame · v0.3.0

Lightroom Classic에서 사진 가장자리에 촬영 정보와 카메라 로고를 넣거나 사진 위에 문구를 얹어 내보내는 Windows x64 플러그인입니다. Lightroom Classic SDK 13 이상을 사용합니다.

[Windows ZIP 다운로드](https://github.com/yunhyok/lightroom-exif-frame/releases/download/v0.3.0/Lightroom-EXIF-Frame-0.3.0-Windows-x64.zip) · [릴리스와 체크섬](https://github.com/yunhyok/lightroom-exif-frame/releases/tag/v0.3.0) · [사용자 가이드](docs/USER_GUIDE.md) · [검증 기록](docs/VALIDATION_0.3.0.md)

![Windows checks and package](https://github.com/yunhyok/lightroom-exif-frame/actions/workflows/ci.yml/badge.svg)

## 설치와 첫 내보내기

1. Windows ZIP을 고정된 폴더에 풉니다. 실행 파일과 로고, 글꼴이 들어 있는 `bin` 폴더가 필요합니다. GitHub의 자동 생성 Source code 압축 파일에는 실행 파일이 없습니다.
2. Lightroom Classic에서 **파일 → 플러그인 관리자 → 추가**를 열고 `LightroomExifFrame.lrplugin` 폴더를 선택합니다. 기존 사용자는 관리자가 새 폴더를 가리키고 버전이 0.3.0인지 확인하세요.
3. **내보내기 → 내보낼 위치 → EXIF Frame**을 선택합니다. 저장 위치와 파일 이름은 Lightroom 기본 패널에서 정하고, 아래의 EXIF Frame 섹션에서 파일 형식과 테마를 정합니다.
4. **선택한 사진 미리보기**로 문구와 로고를 확인한 뒤 내보냅니다. 로고가 빠졌다면 플러그인 관리자에서 **진단**을 실행해 `SVG files: 93/93`과 글꼴 파일 상태를 확인하세요.

## 16가지 테마

[EXIF Frame](https://exif-frame.yuru.cam/) 0.4.102 Beta의 16가지 기본 내보내기를 실측했습니다. 여백은 Lightroom이 렌더링한 사진 너비에 맞춰 계산합니다. 예를 들어 너비 1800px의 사진을 Strap으로 내보내면 하단에 132px 띠가 추가됩니다. 기존 프리셋의 띠 높이와 여백 비율을 사용하려면 **여백 방식 → 직접 설정**을 선택하세요.

| 구성 | 테마 |
|---|---|
| 하단에 촬영 정보를 넣는 방식 | Strap, Simple, One Line, Two Line, Shot On One Line, Shot On Two Line, Monitor, Lightroom |
| 사진 위에 문구를 넣는 방식 | Film, Poster, Tip, Custom One Line, Custom Two Line |
| 테두리와 화면 비율 | Just Frame, CinemaScope |
| 프레임 없이 내보내기 | None |

[Lightroom에서 내보낸 16종 비교 이미지](docs/qa/themes.png)와 [테마별 실측표](docs/VALIDATION_0.3.0.md)를 참고하세요. 중복 제조사 표기를 정리하고 사이트 예시 문구 자리에 촬영 정보와 사용자 입력을 사용합니다. Film에는 DSEG14를 사용합니다.

## 카메라 로고

**Strap**은 로고와 구분선을 카메라·렌즈 문구 왼쪽에 표시합니다. **Shot On 한 줄**과 **Poster**는 로고 추가 옵션이 있습니다. 나머지 테마에는 로고 영역이 없습니다.

61개 브랜드와 제품군의 시대별 SVG 93개를 포함합니다. 1,161개 기종의 [모델 데이터](helper/data/cameras.json)와 모델명 규칙으로 연도를 추정하고, 알 수 없는 기종은 해당 브랜드의 최신 도안을 사용합니다. 제조사를 식별하지 못하면 사용 가능한 제조사명을 표시합니다. 연도 및 도안은 [프로젝트의 매핑 기준](docs/BRAND_LOGO_HISTORY.md)에 따르며 일부 로고는 재구성본입니다.

저장된 PNG에서 추출한 비교표를 열어 보세요.

[컬러 · 밝은 배경](docs/qa/brand-light.png) · [컬러 · 어두운 배경](docs/qa/brand-dark.png) · [모노크롬 · 밝은 배경](docs/qa/mono-light.png) · [모노크롬 · 어두운 배경](docs/qa/mono-dark.png)

## 파일 형식과 메타데이터

- JPEG와 PNG는 sRGB, Adobe RGB, ProPhoto RGB를 지원합니다. PNG는 8비트와 16비트 중 선택할 수 있습니다. WebP는 sRGB 8비트로 저장하며 무손실 옵션을 지원합니다.
- Lightroom의 TIFF16에 남은 메타데이터를 기준으로 복사합니다. 잘라내기와 여백을 반영해 지원하는 얼굴 영역의 위치를 다시 계산합니다. 사진 위에 인쇄하는 정보는 메타데이터 제거 설정과 별도로 확인하세요.
- 일괄 내보내기에서 원본 경로를 보호하고 **묻기**를 선택하면 충돌 파일마다 처리 방법을 확인합니다.

## 개발과 검사

Windows x64와 Python 3.12에서 다음 명령을 실행합니다. 전체 로고 검사에는 배포용 실행 파일이 필요합니다.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe scripts\build.py
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe scripts\verify_logo_exports.py
```

[헬퍼 프로토콜](docs/protocol.md) · [서드파티 라이선스와 글꼴](THIRD_PARTY_NOTICES.md) · [Windows 검사 워크플로](.github/workflows/ci.yml)
