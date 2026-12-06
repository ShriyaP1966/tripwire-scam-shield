// Family Alert Card: drawn in the browser on a canvas. Nothing is sent to the server. The user's
// message is only included when they tick the box.
import { t } from "./i18n.js";

const W = 1080;
const H = 1350;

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

function drawLines(ctx, lines, x, y, lh, max) {
  const shown = lines.slice(0, max);
  if (lines.length > max) shown[max - 1] = `${shown[max - 1]}…`;
  shown.forEach((l, i) => ctx.fillText(l, x, y + i * lh));
  return y + shown.length * lh;
}

function shield(ctx, x, y, size) {
  const k = size / 64;
  ctx.save();
  ctx.translate(x, y);
  ctx.scale(k, k);
  ctx.fillStyle = "#1d3a7a";
  ctx.fill(new Path2D("M32 4 8 13v17c0 15.5 10.2 25.9 24 30 13.8-4.1 24-14.5 24-30V13L32 4Z"));
  ctx.strokeStyle = "#f2a900";
  ctx.lineWidth = 3.2;
  ctx.lineCap = "round";
  ctx.stroke(new Path2D("M6 33h52"));
  ctx.fillStyle = "#f2a900";
  ctx.beginPath();
  ctx.arc(32, 33, 7.5, 0, Math.PI * 2);
  ctx.fill();
  ctx.restore();
}

export async function buildFamilyCard(result, message) {
  const canvas = document.createElement("canvas");
  canvas.width = W;
  canvas.height = H;
  const ctx = canvas.getContext("2d");
  const font = getComputedStyle(document.body).fontFamily;
  const pad = 80;

  ctx.fillStyle = "#0b1530";
  ctx.fillRect(0, 0, W, H);
  ctx.fillStyle = "#f2a900";
  ctx.fillRect(0, 0, W, 18);
  shield(ctx, pad, 70, 120);
  ctx.fillStyle = "#ffffff";
  ctx.font = `700 64px ${font}`;
  ctx.fillText(t("ui.fam.card_title"), pad + 150, 150);

  const pb = result.playbook;
  ctx.fillStyle = "#f2a900";
  ctx.font = `700 54px ${font}`;
  let y = drawLines(ctx, wrap(ctx, pb ? pb.name : result.verdict.label, W - pad * 2), pad, 300, 68, 3) + 20;

  ctx.fillStyle = "#e8edf8";
  ctx.font = `400 40px ${font}`;
  const flags = pb ? pb.red_flags : [result.verdict.reason];
  for (const f of flags.slice(0, 3)) y = drawLines(ctx, wrap(ctx, `• ${f}`, W - pad * 2), pad, y + 20, 54, 3);

  if (message) {
    y += 40;
    ctx.fillStyle = "#1b2645";
    ctx.fillRect(pad - 20, y - 10, W - pad * 2 + 40, 260);
    ctx.fillStyle = "#b3bdd3";
    ctx.font = `italic 400 34px ${font}`;
    drawLines(ctx, wrap(ctx, `“${message.slice(0, 260)}”`, W - pad * 2), pad, y + 44, 46, 5);
    y += 270;
  }

  ctx.fillStyle = "#ffffff";
  ctx.font = `700 42px ${font}`;
  y = Math.max(y + 40, H - 380);
  drawLines(ctx, wrap(ctx, t("ui.fam.card_rule"), W - pad * 2), pad, y, 56, 3);
  ctx.fillStyle = "#f2a900";
  ctx.fillRect(pad, H - 200, W - pad * 2, 110);
  ctx.fillStyle = "#0b1530";
  ctx.font = `700 44px ${font}`;
  ctx.fillText(t("ui.fam.card_help"), pad + 30, H - 130);
  ctx.fillStyle = "#b3bdd3";
  ctx.font = `400 28px ${font}`;
  ctx.fillText(t("ui.fam.card_footer"), pad, H - 40);

  const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/png"));
  return { blob, url: URL.createObjectURL(blob), text: result.share_text };
}
