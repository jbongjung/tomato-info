# 장부·일지 가족 암호 (Apps Script 인증) 배포 안내

앱(웹) 쪽은 이미 준비돼 있다. 장부·일지 탭에서 폰마다 한 번 암호를 입력하면
그 폰에만 저장되고, 이후 모든 시트 요청에 암호가 붙는다. 날씨·시세·방역·도감은
암호 없이 그대로 보인다. 암호를 틀려도 기록은 지워지지 않고 재입력 안내만 뜬다.

남은 일은 구글 Apps Script 쪽에 아래 검사를 붙이는 것뿐이다. **기존 코드를
통째로 교체하지 말고**, 조각을 붙이고 두 군데에 검사 줄만 넣는다.

## 순서 (이 순서대로 해야 중간에 안 막힌다)

1. **가족 암호를 정한다.** 부모님이 입력하기 쉬우면서 길수록 좋다.
   암호를 코드·저장소·문서에 적지 않는다.
2. **스크립트 속성을 먼저 넣는다.** Apps Script 편집기 왼쪽 톱니바퀴
   (프로젝트 설정) → 아래쪽 "스크립트 속성" → 속성 추가:
   - 속성 이름: `SHEET_AUTH_TOKEN`
   - 값: 정한 가족 암호
3. **인증 조각을 붙인다.** 편집기에서 기존 코드 맨 아래에 아래 조각을 붙여넣는다.
4. **검사 줄을 넣는다.**
   - `doGet(e)` 함수의 **첫 줄**에:
     ```js
     var authErr = tomatoAuthOk_(e && e.parameter && e.parameter.auth);
     if (authErr) return tomatoAuthReject_(authErr);
     ```
   - `doPost(e)` 함수의 **첫 줄**에:
     ```js
     var tomatoBody = {};
     try { tomatoBody = JSON.parse(e.postData.contents); } catch (err) {}
     var authErr = tomatoAuthOk_(tomatoBody.auth);
     if (authErr) return tomatoAuthReject_(authErr);
     ```
     (기존 코드가 본문을 이미 파싱하고 있으면 그 변수에서 `.auth`를 읽어도 된다.
     변수 선언은 `var`를 써야 기존 선언과 겹쳐도 오류가 안 난다.)
5. **기존 배포를 새 버전으로 다시 배포한다.** 오른쪽 위 "배포" → "배포 관리" →
   기존 웹 앱 배포의 연필(수정) → 버전에서 "새 버전" 선택 → "배포".
   ⚠️ "새 배포"를 만들면 웹 앱 주소(URL)가 바뀌어 앱이 시트를 못 찾는다.
   반드시 기존 배포를 수정해 주소를 그대로 유지한다.
6. **확인한다.**
   - 브라우저에서 웹 앱 주소를 그냥 열면
     `{"ok":false,"error":"unauthorized"}` 가 보여야 한다.
   - 앱 장부 탭에서 가족 암호를 입력하면 장부가 열린다.
   - 부모님 폰마다 장부나 일지 탭에서 한 번씩 입력한다.

## 붙여넣을 조각

```js
/* ===== 가족 암호 검사 (토마와 마토) =====
   스크립트 속성 SHEET_AUTH_TOKEN 과 요청의 auth 값이 같을 때만 통과.
   속성이 없으면 auth_not_configured 로 막는다(설정 전 배포 사고 방지). */
function tomatoAuthOk_(provided) {
  var expected = PropertiesService.getScriptProperties().getProperty('SHEET_AUTH_TOKEN');
  if (!expected) return 'auth_not_configured';
  var given = String(provided == null ? '' : provided);
  // 길이가 달라도 끝까지 비교해 타이밍으로 암호를 추측하기 어렵게 한다.
  var diff = given.length ^ expected.length;
  var n = Math.max(given.length, expected.length);
  for (var i = 0; i < n; i++) {
    diff |= (given.charCodeAt(i % Math.max(given.length, 1)) || 0) ^
            (expected.charCodeAt(i % Math.max(expected.length, 1)) || 0);
  }
  return diff === 0 ? '' : 'unauthorized';
}

function tomatoAuthReject_(code) {
  return ContentService
    .createTextOutput(JSON.stringify({ ok: false, error: code }))
    .setMimeType(ContentService.MimeType.JSON);
}
```

주의: 기존 성공 응답 JSON에 `ok: false`가 들어 있으면 앱이 실패로 본다.
성공 응답은 `ok: true`이거나 `ok` 항목이 없어야 한다.

## 알아둘 것

- **서버 설정을 마칠 때까지는** 앱에서 아무 암호나 입력해도 장부가 열린다
  (서버가 아직 검사하지 않으므로). 서버 설정을 먼저 끝내고, 부모님께는
  정확한 암호를 알려드리는 게 좋다. 이미 다른 값을 입력한 폰은 서버 설정 뒤
  "암호가 맞지 않아요" 카드가 뜨고, 다시 입력하면 된다. 기록은 안 지워진다.
- 암호는 GET 요청 주소와 POST 본문에 실려 간다. 웹 앱 주소와 암호를
  가족 밖으로 공유하지 않는다.
- **암호를 바꾸려면** 스크립트 속성 값만 바꾸고, 각 폰 장부·일지 화면의
  "가족 암호 다시 입력" 버튼으로 새 암호를 넣는다. 재배포는 필요 없다.
- 장부를 리셋하고 싶으면 시트에서 출하·경비 행만 지운다.
  품종이 `일지`·`공유알람`·`일정알람`인 행은 일지·알람·일정 데이터라
  지우지 않는다.
