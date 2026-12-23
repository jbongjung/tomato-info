# 경비 영수증 사진 히스토리 (구글 드라이브 전용 폴더) 배포 안내

경비 저장 때 찍은 영수증 사진을 가족 사진 폴더와 섞지 않고, 드라이브의
전용 비공개 폴더 `토마와 마토 영수증 사진`에 따로 보관한다. 앱은 가족 암호를
확인한 Apps Script를 통해서만 사진을 올리고·목록을 보고·사진을 내려받고·지운다.
드라이브 직접 링크는 앱에 노출하지 않는다.

## 순서 (이 순서대로 해야 사진이 저장된 것처럼 보이는 사고가 없다)

1. **서버 조각을 붙인다.** Apps Script 편집기에서 기존 코드 맨 아래에 아래
   조각을 붙여넣는다. 기존 코드를 통째로 교체하지 않는다.
2. **연결 줄을 넣는다.** 가족 암호 검사를 통과한 **뒤**에 넣어야 한다.
   - `doGet(e)` 안, 암호 검사 다음 줄:
     ```js
     var receiptOut = tomatoReceiptHandleGet_(e);
     if (receiptOut) return receiptOut;
     ```
   - `doPost(e)` 안, 본문을 파싱하고 암호 검사를 통과한 다음 줄.
     본문 변수가 `tomatoBody`가 아니면 실제 변수명으로 바꾼다:
     ```js
     var receiptOut = tomatoReceiptHandlePost_(tomatoBody);
     if (receiptOut) return receiptOut;
     ```
3. **기존 배포를 새 버전으로 다시 배포한다.** 오른쪽 위 "배포" → "배포 관리" →
   기존 웹 앱 배포의 연필(수정) → 버전에서 "새 버전" 선택 → "배포".
   ⚠️ "새 배포"를 만들면 웹 앱 주소(URL)가 바뀌어 앱이 시트를 못 찾는다.
   반드시 기존 배포를 수정해 주소를 그대로 유지한다.
   처음 실행 때 드라이브 접근 권한을 물으면 허용한다(영수증 폴더를 만들고
   사진을 넣고 꺼내는 데 필요하다).
4. **확인한다.**
   - 브라우저에서 웹 앱 주소를 그냥 열면 여전히
     `{"ok":false,"error":"unauthorized"}` 가 보여야 한다(암호 검사가 먼저다).
   - 앱 장부 → 기록 보기에 "영수증 사진" 칸이 뜨고, 경비를 사진과 함께
     저장하면 드라이브에 `토마와 마토 영수증 사진` 폴더가 생긴다.
   - 폴더 공유 설정은 바꾸지 않는다. 링크 공유를 켜지 않는 게 핵심이다.

서버가 준비되기 전에 앱만 먼저 올라가도 사진이 사라지지는 않는다. 앱은 서버가
저장했다고 확인해 줄 때만 "드라이브에 저장됐어요"라고 말하고, 확인이 안 되면
사진을 그 폰 안에 잠시 보관해 두었다가 다음에 다시 올린다.

## 붙여넣을 조각

```js
/* ===== 경비 영수증 사진 (토마와 마토) =====
   전용 비공개 폴더에만 저장한다. 가족 사진 폴더와 섞지 않는다.
   모든 요청은 가족 암호 검사를 통과한 뒤에만 여기로 온다.
   사진 파일 설명(description)에 연결 정보(JSON)를 넣어 둔다. */
var TOMATO_RECEIPT_FOLDER_NAME_ = '토마와 마토 영수증 사진';
var TOMATO_RECEIPT_FOLDER_PROP_ = 'RECEIPT_FOLDER_ID';
var TOMATO_RECEIPT_MAX_B64_ = 2600000; // 약 1.9MB. 앱이 1600px JPEG로 줄여 보낸다.

function tomatoReceiptJson_(obj) {
  return ContentService
    .createTextOutput(JSON.stringify(obj))
    .setMimeType(ContentService.MimeType.JSON);
}

function tomatoReceiptFolder_() {
  var props = PropertiesService.getScriptProperties();
  var savedId = props.getProperty(TOMATO_RECEIPT_FOLDER_PROP_);
  if (savedId) {
    try {
      var saved = DriveApp.getFolderById(savedId);
      if (saved && !saved.isTrashed()) return saved;
    } catch (err) { /* 폴더가 지워졌으면 아래에서 새로 만든다 */ }
  }
  var found = DriveApp.getFoldersByName(TOMATO_RECEIPT_FOLDER_NAME_);
  var folder = null;
  while (found.hasNext()) {
    var candidate = found.next();
    if (!candidate.isTrashed()) { folder = candidate; break; }
  }
  if (!folder) folder = DriveApp.createFolder(TOMATO_RECEIPT_FOLDER_NAME_);
  // 공유 설정을 건드리지 않는다. 만든 직후 기본값(비공개) 그대로 둔다.
  props.setProperty(TOMATO_RECEIPT_FOLDER_PROP_, folder.getId());
  return folder;
}

function tomatoReceiptMeta_(file) {
  try {
    var meta = JSON.parse(file.getDescription() || '{}');
    if (meta && meta.kind === 'tomato-receipt' && meta.id) return meta;
  } catch (err) {}
  return null;
}

function tomatoReceiptFind_(folder, id) {
  var files = folder.getFiles();
  while (files.hasNext()) {
    var file = files.next();
    if (file.isTrashed()) continue;
    var meta = tomatoReceiptMeta_(file);
    if (meta && meta.id === id) return { file: file, meta: meta };
  }
  return null;
}

function tomatoReceiptPublicMeta_(meta) {
  return {
    id: meta.id,
    date: meta.date || '',
    total: Number(meta.total) || 0,
    categories: Array.isArray(meta.categories) ? meta.categories : [],
    expenseIds: Array.isArray(meta.expenseIds) ? meta.expenseIds : [],
    createdAt: meta.createdAt || '',
    updatedAt: meta.updatedAt || ''
  };
}

function tomatoReceiptValidId_(id) {
  return /^rcpt_[A-Za-z0-9_-]{8,80}$/.test(String(id || ''));
}

function tomatoReceiptCleanExpenseIds_(ids) {
  if (!Array.isArray(ids)) return null;
  var out = [];
  for (var i = 0; i < ids.length && i < 50; i++) {
    var id = String(ids[i] || '');
    if (!/^[A-Za-z0-9_-]{3,100}$/.test(id)) return null;
    if (out.indexOf(id) < 0) out.push(id);
  }
  return out.length ? out : null;
}

function tomatoReceiptList_() {
  var folder = tomatoReceiptFolder_();
  var files = folder.getFiles();
  var receipts = [];
  while (files.hasNext()) {
    var file = files.next();
    if (file.isTrashed()) continue;
    var meta = tomatoReceiptMeta_(file);
    if (meta) receipts.push(tomatoReceiptPublicMeta_(meta));
  }
  receipts.sort(function (a, b) {
    return String(b.date + b.createdAt).localeCompare(String(a.date + a.createdAt));
  });
  return tomatoReceiptJson_({
    ok: true, receiptPhotos: true, version: 1,
    receipts: receipts.slice(0, 300)
  });
}

function tomatoReceiptGet_(id) {
  if (!tomatoReceiptValidId_(id)) {
    return tomatoReceiptJson_({ ok: false, error: 'bad_receipt_id' });
  }
  var folder = tomatoReceiptFolder_();
  var found = tomatoReceiptFind_(folder, id);
  if (!found) return tomatoReceiptJson_({ ok: false, error: 'receipt_not_found' });
  var blob = found.file.getBlob();
  return tomatoReceiptJson_({
    ok: true, receiptPhotos: true, version: 1,
    receipt: tomatoReceiptPublicMeta_(found.meta),
    mimeType: blob.getContentType() || 'image/jpeg',
    dataBase64: Utilities.base64Encode(blob.getBytes())
  });
}

function tomatoReceiptUpload_(body) {
  var input = (body && body.receipt) || {};
  var id = String(input.id || '');
  var date = String(input.date || '');
  var total = Number(input.total);
  var expenseIds = tomatoReceiptCleanExpenseIds_(input.expenseIds);
  var dataBase64 = String(input.dataBase64 || '');
  if (!tomatoReceiptValidId_(id) || !/^\d{4}-\d{2}-\d{2}$/.test(date) ||
      !isFinite(total) || total < 0 || !expenseIds ||
      !dataBase64 || dataBase64.length > TOMATO_RECEIPT_MAX_B64_ ||
      !/^[A-Za-z0-9+/=\s]+$/.test(dataBase64)) {
    return tomatoReceiptJson_({ ok: false, error: 'bad_receipt' });
  }
  var categories = [];
  if (Array.isArray(input.categories)) {
    for (var i = 0; i < input.categories.length && i < 20; i++) {
      var name = String(input.categories[i] || '').slice(0, 40);
      if (name && categories.indexOf(name) < 0) categories.push(name);
    }
  }
  var lock = LockService.getScriptLock();
  lock.waitLock(30000);
  try {
    var folder = tomatoReceiptFolder_();
    var existing = tomatoReceiptFind_(folder, id);
    var now = new Date().toISOString();
    if (existing) {
      // 같은 사진을 다시 올리면(일부 경비만 먼저 저장된 경우 등) 연결만 합친다.
      var merged = existing.meta.expenseIds.slice();
      expenseIds.forEach(function (expenseId) {
        if (merged.indexOf(expenseId) < 0) merged.push(expenseId);
      });
      existing.meta.expenseIds = merged;
      existing.meta.date = date;
      existing.meta.total = total;
      existing.meta.categories = categories;
      existing.meta.updatedAt = now;
      existing.file.setDescription(JSON.stringify(existing.meta));
      return tomatoReceiptJson_({
        ok: true, receiptPhotos: true, version: 1, alreadySaved: true,
        receipt: tomatoReceiptPublicMeta_(existing.meta)
      });
    }
    var bytes;
    try {
      bytes = Utilities.base64Decode(dataBase64);
    } catch (err) {
      return tomatoReceiptJson_({ ok: false, error: 'bad_receipt_image' });
    }
    if (!bytes || !bytes.length || bytes.length > 2000000) {
      return tomatoReceiptJson_({ ok: false, error: 'bad_receipt_image' });
    }
    var meta = {
      kind: 'tomato-receipt', id: id, date: date, total: total,
      categories: categories, expenseIds: expenseIds,
      createdAt: now, updatedAt: now
    };
    var blob = Utilities.newBlob(bytes, 'image/jpeg', date + '_' + id + '.jpg');
    var file = folder.createFile(blob);
    file.setDescription(JSON.stringify(meta));
    return tomatoReceiptJson_({
      ok: true, receiptPhotos: true, version: 1,
      receipt: tomatoReceiptPublicMeta_(meta)
    });
  } finally {
    lock.releaseLock();
  }
}

function tomatoReceiptUpdateMeta_(body) {
  var id = String((body && body.id) || '');
  var expenseIds = tomatoReceiptCleanExpenseIds_(body && body.expenseIds);
  if (!tomatoReceiptValidId_(id) || !expenseIds) {
    return tomatoReceiptJson_({ ok: false, error: 'bad_receipt' });
  }
  var lock = LockService.getScriptLock();
  lock.waitLock(30000);
  try {
    var folder = tomatoReceiptFolder_();
    var found = tomatoReceiptFind_(folder, id);
    if (!found) return tomatoReceiptJson_({ ok: true, receiptPhotos: true, version: 1, alreadyGone: true });
    found.meta.expenseIds = expenseIds;
    if (body.date && /^\d{4}-\d{2}-\d{2}$/.test(String(body.date))) found.meta.date = String(body.date);
    if (isFinite(Number(body.total)) && Number(body.total) >= 0) found.meta.total = Number(body.total);
    found.meta.updatedAt = new Date().toISOString();
    found.file.setDescription(JSON.stringify(found.meta));
    return tomatoReceiptJson_({
      ok: true, receiptPhotos: true, version: 1,
      receipt: tomatoReceiptPublicMeta_(found.meta)
    });
  } finally {
    lock.releaseLock();
  }
}

function tomatoReceiptDelete_(body) {
  var id = String((body && body.id) || '');
  if (!tomatoReceiptValidId_(id)) {
    return tomatoReceiptJson_({ ok: false, error: 'bad_receipt_id' });
  }
  var lock = LockService.getScriptLock();
  lock.waitLock(30000);
  try {
    var folder = tomatoReceiptFolder_();
    var found = tomatoReceiptFind_(folder, id);
    if (found) found.file.setTrashed(true); // 완전 삭제가 아니라 휴지통으로
    return tomatoReceiptJson_({
      ok: true, receiptPhotos: true, version: 1,
      deleted: !!found, id: id
    });
  } finally {
    lock.releaseLock();
  }
}

/* doGet/doPost에서 가족 암호 검사를 통과한 뒤에 부른다.
   영수증 요청이 아니면 null을 돌려 기존 처리가 그대로 이어지게 한다. */
function tomatoReceiptHandleGet_(e) {
  var action = e && e.parameter && e.parameter.action;
  if (action === 'receiptList') return tomatoReceiptList_();
  if (action === 'receiptPhoto') return tomatoReceiptGet_(e.parameter.id);
  return null;
}

function tomatoReceiptHandlePost_(body) {
  var action = body && body.action;
  if (action === 'receiptUpload') return tomatoReceiptUpload_(body);
  if (action === 'receiptUpdateMeta') return tomatoReceiptUpdateMeta_(body);
  if (action === 'receiptDelete') return tomatoReceiptDelete_(body);
  return null;
}
```

## 알아둘 것

- 가족 암호를 아는 사람은 영수증 사진을 전부 볼 수 있다. 장부와 같은 경계다.
- 경비 기록을 지우면 연결된 사진도 드라이브 휴지통으로 같이 간다.
  여러 경비가 한 사진에 붙어 있으면, 마지막 경비를 지울 때만 사진이 간다.
- 사진은 앱에서 긴 변 1600px JPEG로 줄여 올리며, 이 과정에서 위치정보
  (EXIF)가 떨어져 나간다. 원본 그대로는 올리지 않는다.
- 폴더를 직접 지우면 다음 업로드 때 같은 이름으로 새로 만든다. 지운 폴더
  안 사진은 휴지통에서 복구해야 한다.
