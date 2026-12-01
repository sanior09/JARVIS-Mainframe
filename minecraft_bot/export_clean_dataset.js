/**
 * Clean & export ./conversation_logs/training_pairs.jsonl into ./conversation_logs/training_clean.jsonl
 * Output format: strict {"messages": [...]} (no extra metadata), ready for OpenAI/Groq/Unsloth SFT.
 */

const fs = require('fs');
const path = require('path');

const LOG_DIR = path.join(__dirname, 'conversation_logs');
const INPUT_PATH = path.join(LOG_DIR, 'training_pairs.jsonl');
const OUTPUT_PATH = path.join(LOG_DIR, 'training_clean.jsonl');

function isSystemNoiseUser(text) {
    const s = String(text || '').trim();
    if (!s) return true;
    if (s.endsWith(']')) return true;
    if (/^(?:Teleported |Set |Given |Summoned |Killed |Cleared |Changed |Time set )/i.test(s)) return true;
    return false;
}

function isKnownLoopReply(userText, assistantText) {
    const u = String(userText || '').trim();
    const a = String(assistantText || '').trim();
    // Drop historical failed-shelter loop repeats when user was NOT asking to build a house
    if (a.includes('พื้นที่ตรงนี้ไม่ค่อยเรียบหรือวางบล็อกไม่ได้') &&
        !/(?:สร้างบ้าน|กระท่อม|ที่พัก|shelter|build)/i.test(u)) {
        return true;
    }
    return false;
}

function exportCleanDataset() {
    if (!fs.existsSync(INPUT_PATH)) {
        console.log('No training_pairs.jsonl found yet.');
        return { total: 0, kept: 0, skipped: 0 };
    }

    const lines = fs.readFileSync(INPUT_PATH, 'utf8')
        .split(/\r?\n/)
        .map(l => l.trim())
        .filter(Boolean);

    const seen = new Set();
    const cleanRows = [];
    let skipped = 0;

    for (const line of lines) {
        let row;
        try {
            row = JSON.parse(line);
        } catch (e) {
            skipped++;
            continue;
        }
        const msgs = Array.isArray(row?.messages) ? row.messages : null;
        if (!msgs || msgs.length < 3) {
            skipped++;
            continue;
        }
        const userMsg = msgs.find(m => m.role === 'user')?.content || '';
        const assistantMsg = msgs.find(m => m.role === 'assistant')?.content || '';

        if (isSystemNoiseUser(userMsg) || !assistantMsg.trim() || isKnownLoopReply(userMsg, assistantMsg)) {
            skipped++;
            continue;
        }

        const dedupKey = `${userMsg.trim()}|||${assistantMsg.trim()}`;
        if (seen.has(dedupKey)) {
            skipped++;
            continue;
        }
        seen.add(dedupKey);

        cleanRows.push(JSON.stringify({ messages: msgs }));
    }

    fs.writeFileSync(OUTPUT_PATH, cleanRows.join('\n') + (cleanRows.length ? '\n' : ''), 'utf8');
    return { total: lines.length, kept: cleanRows.length, skipped, outputPath: OUTPUT_PATH };
}

if (require.main === module) {
    const stats = exportCleanDataset();
    console.log(`[EXPORT CLEAN] total=${stats.total} kept=${stats.kept} skipped=${stats.skipped} -> ${stats.outputPath || ''}`);
}

module.exports = { exportCleanDataset };
