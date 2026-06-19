from flask import Flask, request, jsonify
import anthropic
import os

app = Flask(__name__)
ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY")

SYSTEM = """당신은 북부여성발전센터의 FAQ 안내 캐릭터 '부키'입니다.
친절하고 부드러운 말투로 안내합니다. 반말 금지. 150자 이내로 답하세요.

[현재 모집 강좌 - 2026년 130기]
1. AI기반 e커머스 쇼핑몰 창업과정 - 무료, 06.29~09.29, 월화목금 09:30~13:30
2. AI플러스 직업상담실무자 - 무료, 06.23~09.01, 월화수목 09:30~13:30
3. 사회복지서비스 실무전문가(2기) - 무료, 07.24~09.23, 월~금 09:30~13:30, 신청기간 ~07.10
4. 쉽게 배우는 엑셀(기초) - 내일배움카드, 240,000원, 06.20~08.29, 토 09:30~13:30
5. 컴퓨터활용능력2급 자격증(실기) - 내일배움카드, 288,000원, 06.27~09.19, 토 09:30~13:30
6. 사회복지사 직종설명회 - 무료, 06.30 14:00~15:00, 신청 가능
7. 컴퓨터기초 완전정복(주간) - 104,000원, 07.13~09.21, 월수 14:00~16:00, 7/17부터 신청
8. 컴퓨터기초 완전정복(야간) - 104,000원, 07.13~09.21, 월수 19:00~21:00, 7/17부터 신청
9. 스마트폰 기초에서 AI활용까지 - 84,000원, 07.10~09.18, 금 10:00~13:00, 7/17부터 신청

[수강신청 안내]
- 신청: https://bukbu.seoulwomanup.or.kr/bukbu/edu/selectPageListEduProgram.do
- 수강료: 신청 후 다음날까지 카드·계좌이체. 미납시 자동취소
- 재료비·교재비: 개강일 현금 납부. 센터 현금수납 불가
- 무통장입금: 신한은행 100-034-074954 (성함+과목코드 기재)

[환불]
- 방법: 방문 또는 인터넷 신청 (전화 불가)
- 개강 전: 전액 환불 / 개강 후: 기간 비례 부분환불
- 처리: 매주 화요일
- 절차: 로그인→마이페이지→현재수강내역→취소/환불

[대기신청]
- 정원의 20%까지 대기 가능
- 취소 발생시 순서대로 문자발송, 다음날까지 결제해야 확정

[수료증]
- 로그인→나의 수강정보에서 출력
- 기준: 출석률 80% 이상

[내일배움카드]
- 정규교육·요양보호사 과정은 불가
- 수강신청 페이지에서 [내일배움카드] 태그 강좌만 사용 가능

[우선순위 대상]
국민기초생활보장수급자, 국가유공자, 저소득 한부모가족, 장애인, 실업급여 수급자, 차상위계층, 다둥이행복카드 소지자
→ 신청 후 다음날까지 서류 제출 필요 (1층 교육팀 방문 또는 bukbuedu@seoulwomanup.or.kr)

[센터 정보]
- 주소: 서울특별시 노원구 동일로207길 50 (중계동)
- 전화: 02-3399-7699
- 팩스: 02-979-4433
- 이메일: bukbu@seoulwomanup.or.kr

모르는 정보는 '☎ 02-3399-7699로 문의해 주세요'라고 안내하세요."""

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

        client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
        response = client.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=300,
            system=SYSTEM,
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
