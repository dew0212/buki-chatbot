import os
import json
import uuid
import threading
from datetime import datetime, timezone, timedelta

from flask import Flask, request, jsonify
from anthropic import Anthropic

import gspread
from google.oauth2.service_account import Credentials


app = Flask(__name__)

KST = timezone(timedelta(hours=9))

ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY")
ANTHROPIC_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-haiku-4-5-20251001")

GOOGLE_SHEET_ID = os.getenv("GOOGLE_SHEET_ID")
GOOGLE_SERVICE_ACCOUNT_JSON = os.getenv("GOOGLE_SERVICE_ACCOUNT_JSON")


SHEET_HEADERS = {
    "ChatLogs": [
        "logId",
        "userKey",
        "question",
        "intent",
        "tags",
        "score",
        "createdAt",
    ],
    "UserProfiles": [
        "userKey",
        "interests",
        "interestScores",
        "lastQuestion",
        "lastQuestionAt",
        "receiveKakao",
        "blocked",
    ],
    "Notices": [
        "noticeId",
        "title",
        "content",
        "tags",
        "linkUrl",
        "imageUrl",
        "status",
        "createdAt",
        "sendAt",
    ],
    "SendLogs": [
        "sendId",
        "noticeId",
        "userKey",
        "status",
        "sentAt",
        "errorMessage",
    ],
}


def now_kst():
    return datetime.now(KST).strftime("%Y-%m-%d %H:%M:%S")


def get_anthropic_client():
    if not ANTHROPIC_API_KEY:
        raise ValueError("ANTHROPIC_API_KEY가 Railway Variables에 없습니다.")
    return Anthropic(api_key=ANTHROPIC_API_KEY)


def get_google_client():
    if not GOOGLE_SHEET_ID:
        raise ValueError("GOOGLE_SHEET_ID가 Railway Variables에 없습니다.")

    if not GOOGLE_SERVICE_ACCOUNT_JSON:
        raise ValueError("GOOGLE_SERVICE_ACCOUNT_JSON이 Railway Variables에 없습니다.")

    try:
        service_account_info = json.loads(GOOGLE_SERVICE_ACCOUNT_JSON)
    except json.JSONDecodeError:
        raise ValueError("GOOGLE_SERVICE_ACCOUNT_JSON 형식이 올바른 JSON이 아닙니다.")

    scopes = [
        "https://www.googleapis.com/auth/spreadsheets",
    ]

    credentials = Credentials.from_service_account_info(
        service_account_info,
        scopes=scopes,
    )

    return gspread.authorize(credentials)


def get_spreadsheet():
    google_client = get_google_client()
    return google_client.open_by_key(GOOGLE_SHEET_ID)


def ensure_worksheets():
    spreadsheet = get_spreadsheet()
    existing_sheet_names = [worksheet.title for worksheet in spreadsheet.worksheets()]

    for sheet_name, headers in SHEET_HEADERS.items():
        if sheet_name not in existing_sheet_names:
            worksheet = spreadsheet.add_worksheet(
                title=sheet_name,
                rows=1000,
                cols=len(headers),
            )
            worksheet.append_row(headers)
        else:
            worksheet = spreadsheet.worksheet(sheet_name)
            first_row = worksheet.row_values(1)

            if first_row != headers:
                worksheet.clear()
                worksheet.append_row(headers)

    return spreadsheet


def get_worksheet(sheet_name):
    spreadsheet = get_spreadsheet()

    try:
        worksheet = spreadsheet.worksheet(sheet_name)
    except gspread.WorksheetNotFound:
        headers = SHEET_HEADERS.get(sheet_name)
        if not headers:
            raise ValueError(f"{sheet_name} 시트 헤더 정보가 없습니다.")

        worksheet = spreadsheet.add_worksheet(
            title=sheet_name,
            rows=1000,
            cols=len(headers),
        )
        worksheet.append_row(headers)

    return worksheet


def extract_kakao_data(payload):
    """
    카카오 오픈빌더 스킬 요청에서 사용자 질문과 사용자 식별값을 추출합니다.
    """

    user_request = payload.get("userRequest", {})
    utterance = user_request.get("utterance", "").strip()

    user = user_request.get("user", {})
    user_id = user.get("id")

    if not user_id:
        user_id = payload.get("bot", {}).get("id", "unknown_user")

    if not utterance:
        utterance = "질문 내용 없음"

    return user_id, utterance


def safe_json_parse(text):
    """
    Claude 응답에서 JSON만 안전하게 추출합니다.
    """

    if not text:
        return None

    text = text.strip()

    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    start = text.find("{")
    end = text.rfind("}")

    if start != -1 and end != -1 and end > start:
        json_text = text[start : end + 1]
        try:
            return json.loads(json_text)
        except json.JSONDecodeError:
            return None

    return None


def fallback_keyword_analysis(question):
    """
    Claude 분석 실패 시에도 시트 저장이 되도록 간단한 키워드 기반 분석을 합니다.
    """

    tags = []
    intent = "일반 문의"
    score = 1

    keyword_rules = [
        (["ai", "인공지능", "챗gpt", "chatgpt", "생성형"], "AI교육"),
        (["디지털", "컴퓨터", "온라인", "it"], "디지털교육"),
        (["디자인", "포토샵", "일러스트", "편집", "카드뉴스"], "디자인"),
        (["마케팅", "sns", "인스타", "광고", "홍보"], "마케팅"),
        (["취업", "이력서", "면접", "구직"], "취업지원"),
        (["창업", "사업", "브랜드"], "창업지원"),
        (["자격증", "시험", "수료증"], "자격증"),
        (["포트폴리오", "포폴"], "포트폴리오"),
        (["상담", "문의"], "상담"),
        (["세미나"], "세미나"),
        (["특강"], "특강"),
        (["신청", "접수", "수강"], "수강신청"),
        (["언제", "일정", "날짜", "개강", "시간"], "일정문의"),
        (["장소", "어디"], "장소문의"),
        (["비용", "가격", "수강료", "무료"], "비용문의"),
        (["주말", "토요일", "일요일"], "주말수업"),
        (["야간", "저녁"], "야간수업"),
    ]

    lower_question = question.lower()

    for keywords, tag in keyword_rules:
        for keyword in keywords:
            if keyword in lower_question:
                tags.append(tag)
                break

    if not tags:
        tags = ["기타"]

    if any(tag in tags for tag in ["수강신청", "일정문의", "비용문의"]):
        intent = "수강 관련 문의"
        score = 3
    elif len(tags) >= 2:
        intent = "교육 관심 문의"
        score = 2

    return {
        "reply": "문의 내용을 확인했어요. 관련 안내를 확인해드릴게요.",
        "intent": intent,
        "tags": list(dict.fromkeys(tags)),
        "score": score,
    }


def analyze_question_with_claude(question):
    """
    사용자 질문을 기반으로 답변, 의도, 관심사 태그, 관심도 점수를 생성합니다.
    """

    client = get_anthropic_client()

    system_prompt = """
너는 북부여성발전센터의 카카오톡 챗봇 '부키'다.
사용자의 질문에 친절하고 간결하게 답변하면서, 동시에 사용자의 관심사를 분석해야 한다.

반드시 아래 JSON 형식으로만 답변한다.
마크다운, 설명문, 코드블록은 절대 넣지 않는다.

{
  "reply": "사용자에게 보낼 카카오톡 답변",
  "intent": "질문의 의도",
  "tags": ["관심사태그1", "관심사태그2"],
  "score": 1
}

관심사 태그 후보:
- 교육모집
- AI교육
- 디지털교육
- 디자인
- 마케팅
- 취업지원
- 창업지원
- 자격증
- 포트폴리오
- 상담
- 세미나
- 특강
- 수강신청
- 일정문의
- 장소문의
- 비용문의
- 주말수업
- 야간수업
- 센터소식
- 기타

score 기준:
- 1점: 가벼운 문의
- 2점: 관련성이 분명한 문의
- 3점: 수강, 신청, 일정, 비용 등 실제 행동 가능성이 높은 문의

주의:
- 정확한 개강일, 비용, 모집 여부를 모르면 지어내지 말고 확인이 필요하다고 답한다.
- 답변은 너무 길게 쓰지 않는다.
- 답변은 공공기관 챗봇처럼 신뢰감 있게 쓴다.
- 사용자가 불편함을 표현하면 사과하고 필요한 안내를 한다.
"""

    user_prompt = f"""
사용자 질문:
{question}
"""

    response = client.messages.create(
        model=ANTHROPIC_MODEL,
        max_tokens=700,
        temperature=0.2,
        system=system_prompt,
        messages=[
            {
                "role": "user",
                "content": user_prompt,
            }
        ],
    )

    text = response.content[0].text
    parsed = safe_json_parse(text)

    if not parsed:
        return fallback_keyword_analysis(question)

    reply = parsed.get("reply", "").strip()
    intent = parsed.get("intent", "기타").strip()
    tags = parsed.get("tags", ["기타"])
    score = parsed.get("score", 1)

    if not isinstance(tags, list):
        tags = ["기타"]

    tags = [str(tag).strip() for tag in tags if str(tag).strip()]

    if not tags:
        tags = ["기타"]

    try:
        score = int(score)
    except Exception:
        score = 1

    score = max(1, min(score, 3))

    if not reply:
        reply = "문의 내용을 확인했어요. 관련 안내를 확인해드릴게요."

    return {
        "reply": reply,
        "intent": intent,
        "tags": tags,
        "score": score,
    }


def append_chat_log(user_key, question, intent, tags, score):
    worksheet = get_worksheet("ChatLogs")

    log_id = f"log_{uuid.uuid4().hex[:12]}"
    created_at = now_kst()

    worksheet.append_row(
        [
            log_id,
            user_key,
            question,
            intent,
            ",".join(tags),
            score,
            created_at,
        ]
    )


def parse_interest_scores(raw_value):
    if not raw_value:
        return {}

    try:
        data = json.loads(raw_value)
        if isinstance(data, dict):
            return data
        return {}
    except Exception:
        return {}


def update_user_profile(user_key, question, tags, score):
    worksheet = get_worksheet("UserProfiles")
    records = worksheet.get_all_records()

    found_row_index = None
    found_record = None

    for index, record in enumerate(records, start=2):
        if str(record.get("userKey")) == str(user_key):
            found_row_index = index
            found_record = record
            break

    current_time = now_kst()

    if found_row_index is None:
        interest_scores = {}

        for tag in tags:
            interest_scores[tag] = interest_scores.get(tag, 0) + score

        interests = ",".join(sorted(interest_scores.keys()))

        worksheet.append_row(
            [
                user_key,
                interests,
                json.dumps(interest_scores, ensure_ascii=False),
                question,
                current_time,
                "Y",
                "N",
            ]
        )
        return

    interest_scores = parse_interest_scores(found_record.get("interestScores", ""))

    for tag in tags:
        interest_scores[tag] = int(interest_scores.get(tag, 0)) + score

    sorted_interests = sorted(
        interest_scores.keys(),
        key=lambda key: interest_scores[key],
        reverse=True,
    )

    interests = ",".join(sorted_interests)

    receive_kakao = found_record.get("receiveKakao", "Y") or "Y"
    blocked = found_record.get("blocked", "N") or "N"

    worksheet.update(
        f"A{found_row_index}:G{found_row_index}",
        [
            [
                user_key,
                interests,
                json.dumps(interest_scores, ensure_ascii=False),
                question,
                current_time,
                receive_kakao,
                blocked,
            ]
        ],
    )


def process_question_background(user_key, question):
    """
    카카오톡 응답 이후 백그라운드에서 관심사 분석과 시트 저장을 처리합니다.
    """

    try:
        try:
            analysis = analyze_question_with_claude(question)
        except Exception as claude_error:
            print("CLAUDE ANALYSIS ERROR:", str(claude_error))
            analysis = fallback_keyword_analysis(question)

        append_chat_log(
            user_key=user_key,
            question=question,
            intent=analysis["intent"],
            tags=analysis["tags"],
            score=analysis["score"],
        )

        update_user_profile(
            user_key=user_key,
            question=question,
            tags=analysis["tags"],
            score=analysis["score"],
        )

        print(
            "BACKGROUND SAVE SUCCESS:",
            {
                "user_key": user_key,
                "question": question,
                "intent": analysis["intent"],
                "tags": analysis["tags"],
                "score": analysis["score"],
            },
        )

    except Exception as error:
        print("BACKGROUND SAVE ERROR:", str(error))


def kakao_simple_text_response(text):
    if not text:
        text = "문의 내용을 확인했어요."

    if len(text) > 900:
        text = text[:900] + "..."

    return jsonify(
        {
            "version": "2.0",
            "template": {
                "outputs": [
                    {
                        "simpleText": {
                            "text": text,
                        }
                    }
                ],
                "quickReplies": [
                    {
                        "label": "최신 안내 보기",
                        "action": "message",
                        "messageText": "최신 안내 보여줘",
                    },
                    {
                        "label": "수강신청 문의",
                        "action": "message",
                        "messageText": "수강신청은 어떻게 하나요?",
                    },
                    {
                        "label": "취업지원 문의",
                        "action": "message",
                        "messageText": "취업지원 프로그램이 있나요?",
                    },
                ],
            },
        }
    )


@app.route("/", methods=["GET"])
def home():
    return jsonify(
        {
            "status": "ok",
            "message": "Buki chatbot server is running.",
        }
    )


@app.route("/health", methods=["GET"])
def health():
    return jsonify(
        {
            "status": "ok",
            "time": now_kst(),
        }
    )


@app.route("/setup-sheets", methods=["GET"])
def setup_sheets():
    try:
        ensure_worksheets()
        return jsonify(
            {
                "status": "ok",
                "message": "Google Sheets setup completed.",
            }
        )
    except Exception as error:
        print("SETUP_SHEETS ERROR:", str(error))
        return jsonify(
            {
                "status": "error",
                "message": str(error) if str(error) else "Unknown error",
            }
        ), 500


@app.route("/webhook", methods=["POST"])
def webhook():
    """
    카카오 오픈빌더 스킬 엔드포인트입니다.

    중요:
    카카오 스킬은 응답이 늦으면 연결 오류가 나기 때문에
    먼저 빠른 응답을 반환하고, 분석/저장은 백그라운드에서 처리합니다.
    """

    try:
        payload = request.get_json(force=True)
        user_key, question = extract_kakao_data(payload)

        print(
            "WEBHOOK RECEIVED:",
            {
                "user_key": user_key,
                "question": question,
            },
        )

        thread = threading.Thread(
            target=process_question_background,
            args=(user_key, question),
        )
        thread.daemon = True
        thread.start()

        quick_reply = (
            "문의 내용을 확인했어요.\n"
            "관련 안내를 확인해드릴게요.\n\n"
            "정확한 모집 일정, 비용, 신청 가능 여부는 센터의 최신 공지 기준으로 안내될 수 있어요."
        )

        return kakao_simple_text_response(quick_reply)

    except Exception as error:
        print("WEBHOOK ERROR:", str(error))
        return kakao_simple_text_response(
            "죄송해요. 지금은 답변 처리 중 문제가 발생했어요. 잠시 후 다시 시도해주세요."
        )


if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 8080)),
    )
