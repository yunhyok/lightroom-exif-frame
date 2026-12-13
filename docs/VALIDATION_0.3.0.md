# Lightroom EXIF Frame 0.3.0 검증 기록

2026년 12월 13일에 Windows x64와 Lightroom Classic 16.0.1에서 확인했습니다. [16개 실제 출력 비교표](qa/themes.png)는 테스트 사진의 모서리와 중앙에 식별 표시를 넣어 여백, 잘라내기와 오버레이 위치를 확인하기 위한 이미지입니다.

## 기준 사이트와의 비교

[EXIF Frame 0.4.102 Beta](https://exif-frame.yuru.cam/)에서 같은 3:2 합성 JPEG를 16종 모두 내보냈습니다. EXIF에는 Canon EOS R5, RF50mm F1.2 L USM, ISO 400, 50mm, F2.8, 1/250초, 2025년 6월 21일 14시 35분 10초를 넣었습니다. 사용자의 개인 사진이나 카탈로그는 사이트에 전송하지 않았습니다.

사이트는 지정한 **출력 폭**에 맞춰 사진 크기를 조절합니다. 플러그인은 Lightroom이 준 **사진 폭**을 유지한 채 바깥에 여백을 붙입니다. 아래 비교에서는 웹 결과에서 측정한 사진 영역과 같은 크기의 TIFF16을 만들고 플러그인 실행 파일로 PNG16을 저장했습니다. CinemaScope는 자르기 전 크기를 적었습니다.

| 테마 | 비교용 사진 크기 | 사이트 출력 | 플러그인 출력 | 눈으로 확인한 배치 |
|---|---:|---:|---:|---|
| None | 4096×2730 | 4096×2730 | 4096×2730 | 프레임 없음 |
| Just Frame | 3896×2597 | 4096×2797 | 4096×2797 | 사방 100 |
| Strap | 4096×2730 | 4096×3030 | 4096×3030 | 하단 300, 왼쪽 노출·날짜, 오른쪽 로고·구분선·기종·렌즈 |
| Simple | 3896×2597 | 4096×3097 | 4096×3097 | 좌우·위 100, 아래 400, 굵기가 다른 제조사와 모델명 |
| One Line | 3896×2597 | 4096×2947 | 4096×2947 | 아래 250, 카메라·렌즈·노출 한 줄 |
| Two Line | 3896×2597 | 4096×3047 | 4096×3047 | 아래 350, 카메라·렌즈와 노출 두 줄 |
| Shot On One Line | 4096×2730 | 4096×2930 | 4096×2930 | 하단 200, 문구와 노출을 양 끝에 배치 |
| Shot On Two Line | 3996×2664 | 4096×3164 | 4096×3164 | 좌우 50, 위 200, 아래 300 |
| Film | 4096×2730 | 4096×2730 | 4096×2730 | 하단 양 모서리 세 줄, 오른쪽 F·SEC·ISO |
| Monitor | 4096×2730 | 4096×2830 | 4096×2830 | 검은 바 100, 가로 20·40·60·80% 지점 |
| Lightroom | 3996×2664 | 4096×2864 | 4096×2864 | 좌우·위 50, 아래 150, 노출·카메라·날짜 |
| Custom One Line | 4096×2730 | 4096×2730 | 4096×2730 | 사진 안쪽 하단 한 줄 |
| Custom Two Line | 4096×2730 | 4096×2730 | 4096×2730 | 사진 안쪽 하단 두 줄 |
| Poster | 4096×2730 | 4096×2730 | 4096×2730 | 왼쪽 상단 세 줄과 하단 두 줄 |
| Tip | 4096×2730 | 4096×2730 | 4096×2730 | 상단 태그·제목, 하단 설명 두 줄과 노출 네 항목 |
| CinemaScope | 4096×2730 | 4096×2286 | 4096×2286 | 가운데 1742px와 위아래 272px씩 |

**16종의 가로·세로 치수가 모두 일치했습니다.** 기준 사진과 같은 3:2 조건에서 확인한 결과입니다. 원본 파일, 텍스트 픽셀, 모든 사용자 설정이 동일하다는 뜻은 아닙니다.

- 제조사가 모델명에 이미 포함돼 있으면 한 번만 씁니다. 예를 들어 `Canon Canon EOS R5`는 `Canon EOS R5`로 정리됩니다. 글줄 너비와 로고의 가로 위치가 달라질 수 있습니다.
- 사이트 문구를 확인할 때는 Simple 라벨과 Custom, Poster, Tip의 예시 자리에 같은 문구를 입력해 비교했습니다. 기본 출력에는 실제 메타데이터와 사용자가 채운 문구를 사용합니다. 빈 라벨과 미기록 값은 비워 둡니다.
- 기본 영문은 Barlow를 사용하고 Film은 DSEG14로 근사합니다. 브라우저와 Windows의 글자 그리기, 문자별 자폭, 그림자 및 대체 글꼴에 따라 차이가 납니다. 내장 로고도 프로젝트의 카탈로그를 사용합니다.
- [레이아웃 회귀 검사](../tests/test_themes.py)는 위 측정치와 표시 순서를 고정해 검사합니다. 사이트가 변경되면 온라인 비교를 다시 해야 합니다.

## 제조사와 로고

[모델 목록](../helper/data/cameras.json) 1,161건에 대해 제조사명이 있는 경우와 모델명만 있는 경우를 모두 확인했습니다. 2,322건 모두 등록된 브랜드, 연도, 내장 도안으로 연결됐습니다. 이 검사는 프로젝트 목록과 판별 로직의 일관성을 확인합니다. 기종별 출시 연도와 모든 역사적 로고를 제조사에 개별 대조하지는 않았습니다.

[로고 검사 도구](../scripts/verify_logo_exports.py)는 텍스트를 비운 Strap에 내장 SVG를 하나씩 지정해 PNG를 저장합니다. 1536×160 TIFF16을 넣으면 1536×272 PNG가 나옵니다. 실행 파일에 내장된 도구만 쓸 수 있도록 PATH와 개발 환경 변수를 제한했습니다.

| 배경과 로고 | 저장 결과 | 실제 하단 띠에서 잘라낸 비교표 |
|---|---:|---|
| 밝은 배경 · 컬러 | 93/93 | [컬러 보기](qa/brand-light.png) |
| 어두운 배경 · 컬러 | 93/93 | [컬러 보기](qa/brand-dark.png) |
| 밝은 배경 · 모노크롬 | 93/93 | [모노크롬 보기](qa/mono-light.png) |
| 어두운 배경 · 모노크롬 | 93/93 | [모노크롬 보기](qa/mono-dark.png) |

각 결과의 브랜드·연대·내장 SVG 선택, 출력 크기와 ICC, 띠 안의 위치와 크기를 확인했습니다. 배경과의 8비트 명도 차가 45 이상인 픽셀을 세어 100개 이상인지 검사했으며 실제 최솟값은 657개였습니다. 이 기준은 빈 로고와 잘림을 찾는 용도입니다. 특히 Nikon 2003의 광선과 글자, Motorola 2013의 M, Sony Ericsson·LG의 그라데이션과 Apple·Polaroid의 줄무늬를 비교했습니다. 사용자 지정 색상과 외부 로고의 가독성은 배경에 따라 달라집니다.

## 실제 Lightroom Classic SDK 검사

[별도 검사 코드](../tests/lightroom_themes.lua)를 테스트 카탈로그 사본에서만 실행했습니다. Lightroom이 만든 1800×1200 TIFF16을 사용해 설정 섹션 5개 생성, 사진 메타데이터 읽기, 일괄 원본 목록 확인, Lua 작업 파일과 Windows 헬퍼 호출을 검증했습니다. Lightroom 내보내기 대화상자의 모든 조작과 모든 기종 실사진을 시험한 것은 아닙니다.

- sRGB 16종에 Adobe RGB와 ProPhoto RGB의 Strap을 추가한 **18건**이 [파일 독립 검사](../scripts/verify_theme_smoke.py)를 통과했습니다. 초기 검사에서 발생한 테스트 사진 가져오기 오류는 이미 등록된 합성 사진을 메뉴에서 한 번만 실행한 재검사에서 나타나지 않았습니다.
- 18건 모두 출력 크기, RGB PNG16 형식과 원본 ICC 바이트가 일치했습니다. 세 색공간의 프로파일이 서로 다르고 세 Strap에 빨간 Canon 로고가 표시되는지도 확인했습니다.
- 경계 밖에 프레임을 붙이는 테마와 None은 사진 전체, CinemaScope는 잘라낸 전체 영역, 오버레이 5종은 문자가 없는 중앙 180행의 RGB 16비트 값이 입력 TIFF와 일치했습니다. 오버레이 5종에서는 전체 사진에 실제 변경 픽셀이 있는지도 확인했습니다.
- ProPhoto RGB PNG를 다시 읽을 때 ImageMagick의 PNG 디코더에서 `PCS illuminant is not D50` 경고가 나왔습니다. Lightroom이 만든 TIFF의 ROMM 프로파일과 출력 PNG의 프로파일은 바이트 단위로 같았습니다. 원본 프로파일을 유지했습니다. 일부 뷰어의 표시 차이는 확인하지 않았습니다.

## 자동 검사와 재현

Windows x64, CPython 3.12.12, ImageMagick 7.1.2-32 Q16, ExifTool 13.59에서 빌드 후 **76개 테스트**가 통과했습니다. [Lua 설정과 일괄 내보내기](../tests/test_lua.py), [메타데이터와 얼굴 영역](../tests/test_metadata.py), [형식과 픽셀](../tests/test_render.py), [로고](../tests/test_logos.py), [테마](../tests/test_themes.py), [배포 실행 파일](../tests/test_package.py)을 포함합니다.

Windows의 8.3 짧은 임시 폴더 이름을 사용하면 프로그램이 돌려준 긴 경로를 Lua에서 다른 저장 위치로 판단하는 오류를 재현했습니다. 파일 작업에는 실제 경로를 쓰고, 같은 파일인지 확인한 뒤 Lua 응답에는 요청한 폴더 표기를 유지하도록 수정했습니다. 저장 위치가 같은 폴더인지 확인하는 Lua 검사는 유지했습니다.

```powershell
python scripts/build.py
python -m unittest discover -s tests -v
python scripts/verify_logo_exports.py --workers 4
```

실제 SDK 검사에는 별도 카탈로그와 테스트 플러그인이 필요합니다. 해당 스크립트는 배포 플러그인에 포함되지 않습니다. 실행을 재현할 때는 저장소의 `work/host-test/work` 아래에 폐기 가능한 `Lightroom-Test/Lightroom-Test*.lrcat`, 합성 Canon JPEG `test-input/fixture.jpg`, 빈 `sdk-output` 폴더를 준비합니다. `ThemeCheck.lrplugin`에 빌드된 Lua 파일과 bin을 복사하고 별도 도구 식별자의 라이브러리 메뉴에서만 `Check.lua`를 호출합니다. 검사 진입 조건은 [테스트 소스](../tests/lightroom_themes.lua)에 있으며, 결과는 `python scripts/verify_theme_smoke.py`로 대조합니다.

[Adobe Lightroom Classic 개발 자료](https://developer.adobe.com/lightroom-classic/)와 SDK 문서의 [LrExportSession](https://lrc.mcor.dev/modules/LrExportSession.html), [LrPhoto](https://lrc.mcor.dev/modules/LrPhoto.html), [LrDate](https://lrc.mcor.dev/modules/LrDate.html)를 참고했습니다. [이전 버전의 별도 검증 기록](VALIDATION.md)은 당시 시험 범위를 설명합니다.
