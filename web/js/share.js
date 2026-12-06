// Family Alert Card: drawn in the browser on a canvas. Nothing is sent to the server. The user's
// message is only included when they tick the box.
import { t } from "./i18n.js";

const W = 1080;
const H = 1350;

/** Break text into lines that fit maxWidth on the canvas. */
function wrap(ctx, text, maxWidth) {
  const words = text.split(/\s+/);
  const lines = [];
  let line = "";
  for (const w of words) {
    const test = line ? `${line} ${w}` : w;
    if (ctx.measureText(test).width > maxWidth && line) {
      lines.push(line);
      line = w;
    } else line = test;
  }
  if (line) lines.push(line);
  return lines;
}

/** Draw up to max lines, returning the y after the last one. */
function drawLines(ctx, lines, x, y, lh, max) {
  const shown = lines.slice(0, max);
  if (lines.length > max) shown[max - 1] = `${shown[max - 1]}…`;
  shown.forEach((l, i) => ctx.fillText(l, x, y + i * lh));
  return y + shown.length * lh;
}

/** Draw the Tripwire mark. */
function shield(ctx, x, y, size) {
  const k = size / 64;
  ctx.save();
  ctx.translate(x, y);
  ctx.scale(k, k);
  ctx.fillStyle = "#5a5a55";
  ctx.fill(new Path2D("M32 5 10 13v16c0 14.5 9.4 24.3 22 28.5C44.6 53.3 54 43.5 54 29V13L32 5Z"));
  ctx.strokeStyle = "#c5e86c";
  ctx.lineWidth = 3;
  ctx.lineCap = "round";
  ctx.stroke(new Path2D("M4 33h56"));
  ctx.fillStyle = "#c5e86c";
  ctx.beginPath();
  ctx.arc(32, 33, 6, 0, Math.PI * 2);
  ctx.fill();
  ctx.restore();
}

/**
 * Draw the family alert card on a canvas, entirely on this device.
 * @param {any} result Response from POST /api/analyze.
 * @param {string|null} message Included only when the user ticks the box.
 * @returns {Promise<Blob>} PNG image.
 */
export async function buildFamilyCard(result, message) {
  const canvas = document.createElement("canvas");
  canvas.width = W;
  canvas.height = H;
  const ctx = canvas.getContext("2d");
  const font = getComputedStyle(document.body).fontFamily;
  const pad = 80;

  ctx.fillStyle = "#1a1a19";
  ctx.fillRect(0, 0, W, H);
  ctx.fillStyle = "#c5e86c";
  ctx.fillRect(0, 0, W, 18);
  shield(ctx, pad, 70, 120);
  ctx.fillStyle = "#ffffff";
  ctx.font = `700 64px ${font}`;
  ctx.fillText(t("ui.fam.card_title"), pad + 150, 150);

  const pb = result.playbook;
  ctx.fillStyle = "#c5e86c";
  ctx.font = `700 54px ${font}`;
  let y = drawLines(ctx, wrap(ctx, pb ? pb.name : result.verdict.label, W - pad * 2), pad, 300, 68, 3) + 20;

  ctx.fillStyle = "#ebebe7";
  ctx.font = `400 40px ${font}`;
  const flags = pb ? pb.red_flags : [result.verdict.reason];
  for (const f of flags.slice(0, 3)) y = drawLines(ctx, wrap(ctx, `• ${f}`, W - pad * 2), pad, y + 20, 54, 3);

  if (message) {
    y += 40;
    ctx.fillStyle = "#262624";
    ctx.fillRect(pad - 20, y - 10, W - pad * 2 + 40, 260);
    ctx.fillStyle = "#adada6";
    ctx.font = `italic 400 34px ${font}`;
    drawLines(ctx, wrap(ctx, `“${message.slice(0, 260)}”`, W - pad * 2), pad, y + 44, 46, 5);
    y += 270;
  }

  ctx.fillStyle = "#ffffff";
  ctx.font = `700 42px ${font}`;
  y = Math.max(y + 40, H - 380);
  drawLines(ctx, wrap(ctx, t("ui.fam.card_rule"), W - pad * 2), pad, y, 56, 3);
  ctx.fillStyle = "#c5e86c";
  ctx.fillRect(pad, H - 200, W - pad * 2, 110);
  ctx.fillStyle = "#1a1a19";
  ctx.font = `700 44px ${font}`;
  ctx.fillText(t("ui.fam.card_help"), pad + 30, H - 130);
  ctx.fillStyle = "#adada6";
  ctx.font = `400 28px ${font}`;
  ctx.fillText(t("ui.fam.card_footer"), pad, H - 40);

  const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/png"));
  return { blob, url: URL.createObjectURL(blob), text: result.share_text };
}
