/**
 * J.A.R.V.I.S. Conversation Logger & Fine-Tuning Dataset Recorder
 * Stores all raw dialogue turns and SFT-ready training pairs under ./conversation_logs/
 */

const fs = require('fs');
const path = require('path');

const DEFAULT_SYSTEM_PROMPT =
    'คุณคือ J.A.R.V.I.S. ระบบผู้ช่วยอัจฉริยะส่วนตัวของเจ้านายในเกม Minecraft พูดจาสุภาพ สุขุม ฉลาด กระชับ แทนตัวเองว่า "ผม" หรือ "ระบบ" และเรียกผู้ใช้ว่า "ท่าน" หรือ "เจ้านาย"';

function formatBangkokTimestamp(date = new Date()) {
    try {
        return new Intl.DateTimeFormat('sv-SE', {
            timeZone: 'Asia/Bangkok',
            year: 'numeric',
            month: '2-digit',
            day: '2-digit',
            hour: '2-digit',
            minute: '2-digit',
            second: '2-digit',
            hour12: false
        }).format(date);
    } catch (e) {
        return date.toISOString();
    }
}

function createConversationLogger(options = {}) {
    const logDir = options.logDir || process.env.MC_CONV_LOG_DIR || path.join(__dirname, 'conversation_logs');
    const rawLogPath = path.join(logDir, 'raw_events.jsonl');
    const trainingPath = path.join(logDir, 'training_pairs.jsonl');
    const systemPrompt = options.systemPrompt || DEFAULT_SYSTEM_PROMPT;

    function ensureDir() {
        try {
            fs.mkdirSync(logDir, { recursive: true });
        } catch (err) {
            console.error('[CONV LOG] Failed to create log directory:', err.message);
        }
    }

    ensureDir();

    function appendJsonLine(filePath, payload) {
        try {
            ensureDir();
            fs.appendFileSync(filePath, `${JSON.stringify(payload)}\n`, 'utf8');
            return true;
        } catch (err) {
            console.error('[CONV LOG] Write failed:', err.message);
            return false;
        }
    }

    function logUser({ username = 'Boss', text = '', source = 'ingame_chat', action = '' } = {}) {
        const clean = String(text || '').trim();
        if (!clean) return false;
        const now = new Date();
        return appendJsonLine(rawLogPath, {
            ts: now.toISOString(),
            local_time: formatBangkokTimestamp(now),
            role: 'user',
            username: String(username || 'Boss'),
            source,
            action: action || undefined,
            text: clean
        });
    }

    function logAssistant({ text = '', seq = null, source = 'bot_chat' } = {}) {
        const clean = String(text || '').trim();
        if (!clean || clean.startsWith('/')) return false;
        const now = new Date();
        return appendJsonLine(rawLogPath, {
            ts: now.toISOString(),
            local_time: formatBangkokTimestamp(now),
            role: 'assistant',
            username: 'JARVIS',
            source,
            seq: typeof seq === 'number' ? seq : undefined,
            text: clean
        });
    }

    function logTrainingPair({
        username = 'Boss',
        userText = '',
        replies = [],
        source = 'ingame_chat',
        actionResult = '',
        brainStatus = null
    } = {}) {
        const cleanUser = String(userText || '').trim();
        const assistantReply = (Array.isArray(replies) ? replies : [replies])
            .map(r => String(r || '').trim())
            .filter(Boolean)
            .join('\n')
            .trim();

        if (!cleanUser || !assistantReply) return false;

        const now = new Date();
        const entry = {
            messages: [
                { role: 'system', content: systemPrompt },
                { role: 'user', content: cleanUser },
                { role: 'assistant', content: assistantReply }
            ],
            metadata: {
                ts: now.toISOString(),
                local_time: formatBangkokTimestamp(now),
                username: String(username || 'Boss'),
                source,
                action_result: actionResult ? String(actionResult).slice(0, 120) : undefined,
                model: brainStatus?.model || undefined,
                backend: brainStatus?.backend || undefined,
                thought_action: brainStatus?.last_thought?.action || undefined,
                mc_day: brainStatus?.time_info?.minecraft_day ?? undefined
            }
        };

        return appendJsonLine(trainingPath, entry);
    }

    return {
        logDir,
        rawLogPath,
        trainingPath,
        logUser,
        logAssistant,
        logTrainingPair
    };
}

module.exports = { createConversationLogger, DEFAULT_SYSTEM_PROMPT };
