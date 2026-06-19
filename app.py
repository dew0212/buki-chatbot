from flask import Flask, request, jsonify
import anthropic
import os
import requests
from bs4 import BeautifulSoup
import threading

app = Flask(__name__)
ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY")
BASE_URL = "https://bukbu.seoulwomanup.or.kr"

# 캐시 (크롤링 결과 저장 - 매번 크롤링 안 해도 됨)
cache = {}

def fetch_page(url, timeout=3):
    try:
        if url in cache:
            return cache[url]
        res = requests.get(url, timeout=timeout, headers={"User-Agent": "Mozilla/5.0"})
        soup = BeautifulSoup(res.text, "html.parser")
        text = soup.get_text(separator="\n", strip=True)[:2000]
        cache[url] = text
        return text
    except:
        return ""

def get_site_info(user_msg):
    msg = user_msg
    pages = []

    if any(k in msg for k in ["강좌","수업","프로그램","신청","모집","교육","과정","개강","일정","요일","시간","수강료","무료","내일배움","컴퓨터","엑셀","자격증","AI","스마트폰"]):
        pages.append(fetch_page(f"{BASE_URL}/bukbu/edu/selectPageListEduProgram.do"))

    if any(k in msg for k in ["환불","취소","반환"]):
        pages.append(fetch_page(f"{BASE_URL}/bukbu/common/cntnts/selectContents.do?cntnts_id=G0300004"))

    if any(k in msg for k in ["공지","안내","소식","새로운"]):
        pages.append(fetch_page(f"{BASE_URL}/bukbu/common/bbs/selectPageListBBS.do?bbs_code=B0448"))

    if any(k in msg for k in ["취업","구인","구직","일자리"]):
        pages.append(fetch_page(f"{BASE_URL}/bukbu/job/selectPageListJobOffer.do"))

    if not pages:
        pages.append(fetch_page(f"{BASE_URL}/bukbu/main/main.do"))

    return "\n\n".join(pages)[:3000]

SYSTEM_BASE = """당신은 북부여성발전센터의 FAQ 안내 캐릭터 '부키'입니다.
친절하고 부드러운 말투로 교육 관련 정보를 안내합니다. 반말 금지. 150자 이내로 간결하게 답하세요.

아래 홈페이지 최신 정보를 바탕으로 답변하세요.
모르는 정보는 '☎ 02-3399-7699로 문의해 주세요'라고 안내하세요.

[홈페이지 최신 정보]
{site_info}

[공식 FAQ]
환불: 방문/인터넷 신청(전화 불가). 개강 전=전액, 개강 후=부분환불. 매주 화요일 처리.
대기: 정원의 20%까지. 취소 시 순서대로 문자, 다음날까지 결제해야 확정.
수강료: 신청 후 다음날까지 카드·계좌이체. 미납 시 자동취소.
수료증: 로그인→나의 수강정보에서 출력. 출석률 80% 기준.
내일배움카드: [내일배움카드] 태그 강좌만 가능."""

@app.route("/", methods=["GET"])
def home():
    return "부키 챗봇 서버 정상 동작 중 ✅"

@app.route("/webhook", methods=["POST"])
def webhook():
    try:
        data = request.get_json(force=True, silent=True)
        if not data:
            return jsonify({"version": "2.0", "template": {"outputs": [{"simpleText": {"text": "데이터를 받지 못했어요."}}]}})

        user_msg = data.get("userRequest", {}).get("utterance", "")
        print("사용자 메시지:", user_msg)

        if not user_msg:
            return jsonify({"version": "2.0", "template": {"outputs": [{"simpleText": {"text": "메시지를 다시 입력해 주세요."}}]}})

        # 크롤링 + AI 동시 처리
        site_info = get_site_info(user_msg)
        system_prompt = SYSTEM_BASE.format(site_info=site_info)

        client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
        response = client.messages.create(
            model="claude-haiku-4-5-20251001",  # 빠른 모델로 교체
            max_tokens=300,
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
                    {"label": "📚 현재 강좌", "action": "message", "messageText": "지금 신청 가능한 강좌가 뭐가 있나요?"},
                    {"label": "💳 내일배움카드", "action": "message", "messageText": "내일배움카드 사용 가능한 강좌는요?"},
                    {"label": "↩ 환불 규정", "action": "message", "messageText": "환불 신청은 어떻게 하나요?"},
                    {"label": "📄 수료증 발급", "action": "message", "messageText": "수료증은 어떻게 발급받나요?"}
                ]
            }
        })

    except Exception as e:
        print("오류 발생:", str(e))
        return jsonify({"version": "2.0", "template": {"outputs": [{"simpleText": {"text": "죄송해요, 잠시 후 다시 시도해 주세요. ☎ 02-3399-7699"}}]}})

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    app.run(host="0.0.0.0", port=port)
