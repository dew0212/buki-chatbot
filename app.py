from flask import Flask, request, jsonify
import anthropic
import os

app = Flask(__name__)

ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY")

SYSTEM = """당신은 북부여성발전센터의 FAQ 안내 캐릭터 '부키'입니다.
친절하고 부드러운 말투로 교육 관련 정보를 안내합니다. 반말 금지. 200자 이내로 간결하게 답하세요.

[공식 FAQ]
[FAQ_5] 환불: 방문/인터넷 신청 가능(전화 불가). 개강 전=전액, 개강 후=부분환불. 매주 화요일 처리.
[FAQ_7] 마감: 정원+대기 모두 찼다는 뜻. 변동은 홈페이지에서 실시간 확인.
[FAQ_8] 대기: 정원마감 강좌 대기자 접수. 취소 시 순서대로 문자, 다음날까지 결제해야 확정. 정원의 20%까지 가능.
[FAQ_9] 강좌검색: 수강신청 화면 상세검색 활용(강좌명·강사명·요일·시간).
[FAQ_10] 수강료: 신청 후 다음날까지 카드·계좌이체. 미납 시 자동취소. 재료비·교재비는 개강일 현금. 센터 방문 현금수납 불가.
[FAQ_11] 수료증: 로그인→나의 수강정보에서 출력. 직업교육 수료증 기준=출석률 80%.
[FAQ_12] 취소/환불 절차: 로그인→마이페이지→현재수강내역→수강신청확인/취소/환불.
[FAQ_13] 대기자 확정: 취소 시 순서대로 문자→다음날까지 결제 완료.
[FAQ_14] 내일배움카드: 정규교육·요양보호사 과정은 불가. 가능 강좌는 수강신청 페이지 [내일배움카드] 태그 확인.

없는 정보는 '센터 공지사항 또는 상담 문의를 통해 확인이 필요합니다'라고 안내하세요."""

@app.route("/", methods=["GET"])
def home():
    return "부키 챗봇 서버 정상 동작 중 ✅"

@app.route("/webhook", methods=["POST"])
def webhook():
    try:
        data = request.get_json(force=True, silent=True)
        print("받은 데이터:", data)  # 로그 확인용

        if not data:
            return jsonify({
                "version": "2.0",
                "template": {
                    "outputs": [{"simpleText": {"text": "데이터를 받지 못했어요."}}]
                }
            })

        # 카카오 메시지 추출
        user_msg = data.get("userRequest", {}).get("utterance", "")
        print("사용자 메시지:", user_msg)

        if not user_msg:
            return jsonify({
                "version": "2.0",
                "template": {
                    "outputs": [{"simpleText": {"text": "메시지를 인식하지 못했어요. 다시 입력해 주세요."}}]
                }
            })

        # Anthropic API 호출
        client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
        response = client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=500,
            system=SYSTEM,
            messages=[{"role": "user", "content": user_msg}]
        )

        reply = response.content[0].text
        print("부키 응답:", reply)

        return jsonify({
            "version": "2.0",
            "template": {
                "outputs": [
                    {"simpleText": {"text": reply}}
                ],
                "quickReplies": [
                    {"label": "💳 내일배움카드", "action": "message", "messageText": "내일배움카드 사용이 가능한가요?"},
                    {"label": "💰 수강료 결제", "action": "message", "messageText": "수강료는 어떻게 결제하나요?"},
                    {"label": "↩ 환불 규정", "action": "message", "messageText": "환불 신청은 어떻게 하나요?"},
                    {"label": "📄 수료증 발급", "action": "message", "messageText": "수료증은 어떻게 발급받나요?"}
                ]
            }
        })

    except Exception as e:
        print("오류 발생:", str(e))
        return jsonify({
            "version": "2.0",
            "template": {
                "outputs": [
                    {"simpleText": {"text": "죄송해요, 잠시 후 다시 시도해 주세요."}}
                ]
            }
        })

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    app.run(host="0.0.0.0", port=port)
