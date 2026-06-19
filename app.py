from flask import Flask, request, jsonify
import anthropic
import os
import requests
from bs4 import BeautifulSoup

app = Flask(__name__)
ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY")

BASE_URL = "https://bukbu.seoulwomanup.or.kr"

def fetch_page(url):
    try:
        res = requests.get(url, timeout=5, headers={"User-Agent": "Mozilla/5.0"})
        soup = BeautifulSoup(res.text, "html.parser")
        return soup.get_text(separator="\n", strip=True)
    except:
        return ""

def get_site_info(user_msg):
    """질문 내용에 따라 관련 페이지 크롤링"""
    pages = []

    keywords_courses = ["강좌", "수업", "프로그램", "신청", "모집", "교육", "과정", "개강", "일정", "요일", "시간", "수강료", "무료", "내일배움"]
    keywords_refund = ["환불", "취소", "반환"]
    keywords_cert = ["수료증", "수료", "증명"]
    keywords_job = ["취업", "구인", "구직", "일자리"]
    keywords_notice = ["공지", "안내", "소식"]

    msg = user_msg

    if any(k in msg for k in keywords_courses):
        pages.append(fetch_page(f"{BASE_URL}/bukbu/edu/selectPageListEduProgram.do"))
        pages.append(fetch_page(f"{BASE_URL}/bukbu/common/bbs/selectPageListBBS.do?bbs_code=B0673"))

    if any(k in msg for k in keywords_refund):
        pages.append(fetch_page(f"{BASE_URL}/bukbu/common/cntnts/selectContents.do?cntnts_id=G0300004"))

    if any(k in msg for k in keywords_cert):
        pages.append(fetch_page(f"{BASE_URL}/bukbu/common/cntnts/selectContents.do?cntnts_id=G0300002"))

    if any(k in msg for k in keywords_job):
        pages.append(fetch_page(f"{BASE_URL}/bukbu/job/selectPageListJobOffer.do"))

    if any(k in msg for k in keywords_notice):
        pages.append(fetch_page(f"{BASE_URL}/bukbu/common/bbs/selectPageListBBS.do?bbs_code=B0448"))

    # 기본: 메인 페이지
    if not pages:
        pages.append(fetch_page(f"{BASE_URL}/bukbu/main/main.do"))

    combined = "\n\n".join(pages)
    return combined[:3000]  # 토큰 절약


SYSTEM_BASE = """당신은 북부여성발전센터의 FAQ 안내 캐릭터 '부키'입니다.
친절하고 부드러운 말투로 교육 관련 정보를 안내합니다. 반말 금지. 200자 이내로 간결하게 답하세요.

아래는 홈페이지에서 가져온 최신 정보입니다. 이 정보를 바탕으로 답변하세요.
모르는 정보는 '센터 공지사항 또는 ☎ 02-3399-7699로 문의해 주세요'라고 안내하세요.

[홈페이지 최신 정보]
{site_info}

[공식 FAQ]
환불: 방문/인터넷 신청 가능(전화 불가). 개강 전=전액, 개강 후=부분환불. 매주 화요일 처리.
대기: 정원마감 강좌 대기자 접수. 취소 시 순서대로 문자, 다음날까지 결제해야 확정. 정원의 20%까지.
수강료: 신청 후 다음날까지 카드·계좌이체. 미납 시 자동취소. 재료비·교재비는 개강일 현금.
수료증: 로그인→나의 수강정보에서 출력. 출석률 80% 기준.
내일배움카드: 정규교육·요양보호사 과정은 불가. [내일배움카드] 태그 강좌만 가능."""

@app.route("/", methods=["GET"])
def home():
    return "부키 챗봇 서버 정상 동작 중 ✅"

@app.route("/webhook", methods=["POST"])
def webhook():
    try:
        data = request.get_json(force=True, silent=True)
        print("받은 데이터:", data)

        if not data:
            return jsonify({"version": "2.0", "template": {"outputs": [{"simpleText": {"text": "데이터를 받지 못했어요."}}]}})

        user_msg = data.get("userRequest", {}).get("utterance", "")
        print("사용자 메시지:", user_msg)

        if not user_msg:
            return jsonify({"version": "2.0", "template": {"outputs": [{"simpleText": {"text": "메시지를 인식하지 못했어요. 다시 입력해 주세요."}}]}})

        # 홈페이지 실시간 크롤링
        site_info = get_site_info(user_msg)
        system_prompt = SYSTEM_BASE.format(site_info=site_info)

        client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
        response = client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=500,
            system=system_prompt,
            messages=[{"role": "user", "content": user_msg}]
        )

        reply = response.content[0].text
        print("부키 응답:", reply)

        return jsonify({
            "version": "2.0",
            "template": {
                "outputs": [{"simpleText": {"text": reply}}],
                "quickReplies": [
                    {"label": "📚 현재 강좌 보기", "action": "message", "messageText": "지금 신청 가능한 강좌가 뭐가 있나요?"},
                    {"label": "💳 내일배움카드", "action": "message", "messageText": "내일배움카드 사용 가능한 강좌는요?"},
                    {"label": "↩ 환불 규정", "action": "message", "messageText": "환불 신청은 어떻게 하나요?"},
                    {"label": "📄 수료증 발급", "action": "message", "messageText": "수료증은 어떻게 발급받나요?"}
                ]
            }
        })

    except Exception as e:
        print("오류 발생:", str(e))
        return jsonify({"version": "2.0", "template": {"outputs": [{"simpleText": {"text": "죄송해요, 잠시 후 다시 시도해 주세요."}}]}})

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    app.run(host="0.0.0.0", port=port)
