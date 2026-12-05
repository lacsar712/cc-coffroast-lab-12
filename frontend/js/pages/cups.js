/* 咖啡烘焙曲线台 · 色泽杯测 */
(function () {
  const api = "/api/cups";
  const title = "色泽杯测";
  async function refresh() {
    const rows = await CF.get(api);
    CF.renderTable(document.getElementById("data-table"), rows.items || [], ["id", "status", "note"]);
    const sum = await CF.get(api + "/summary");
    document.getElementById("summary-box").textContent = JSON.stringify(sum, null, 2);
    await refreshInterval();
  }
  async function refreshInterval() {
    const ref = (document.getElementById("rejections-ref") || {}).value;
    const box = document.getElementById("rejections-box");
    const detailBox = document.getElementById("interval-detail");
    if (!ref) {
      if (box) box.textContent = "输入批号可读杯测条拒因与间隔态";
      if (detailBox) detailBox.textContent = "";
      return;
    }
    const detail = await CF.get("/api/cups/interval?batch_no=" + encodeURIComponent(ref));
    if (detailBox) {
      const iv = detail.interval || {};
      const cls = detail.can_recheck ? "ok" : "warn";
      detailBox.innerHTML =
        `<span class="chip ${cls}">${iv.state || "?"}</span> ` +
        `间隔灯=${iv.light || "?"} · 可再检=${detail.can_recheck ? "是" : "否"}` +
        ` · 不足读=${(detail.read_ref || {}).insufficient ?? 0}` +
        ` · 已再检=${(detail.read_ref || {}).already ?? 0}`;
    }
    if (box) {
      const rej = detail.rejections || [];
      box.innerHTML = rej.length
        ? "<ul>" + rej.map(r => `<li><span class="chip warn">拒</span> ${r.batch_no} · ${r.reason}</li>`).join("") + "</ul>"
        : '<span class="chip ok">暂无拒因</span>';
    }
  }
  function bind() {
    CF.wireChrome();
    document.getElementById("btn-refresh").onclick = () => refresh().catch((e) => CF.flash(e, true));
    document.getElementById("action-form").onsubmit = async (e) => {
      e.preventDefault();
      try {
        const fd = new FormData(e.target);
        const body = {};
        fd.forEach((v, k) => { body[k] = v; });
        await CF.post(api, body);
        CF.flash(title + "已写入", false);
        e.target.reset();
        await refresh();
      } catch (ex) { CF.flash(ex, true); }
    };
    const rf = document.getElementById("recheck-form");
    if (rf) rf.onsubmit = async (e) => {
      e.preventDefault();
      try {
        const fd = new FormData(e.target);
        const body = {};
        fd.forEach((v, k) => { body[k] = v; });
        await CF.post(api + "/recheck", body);
        CF.flash("再检色受理（正式色泽零增）", false);
        e.target.reset();
        await refresh();
      } catch (ex) { CF.flash(ex, true); await refreshInterval().catch(() => {}); }
    };
    const rejBtn = document.getElementById("btn-rejections");
    if (rejBtn) rejBtn.onclick = () => refreshInterval().catch((e) => CF.flash(e, true));
    document.getElementById("btn-cross").onclick = async () => {
      try {
        const ref = document.getElementById("cross-ref").value.trim();
        const out = await CF.get("/api/gate/snapshot?ref=" + encodeURIComponent(ref));
        document.getElementById("cross-out").textContent = JSON.stringify(out, null, 2);
        CF.renderReadiness(document.getElementById("readiness-box"), out.readiness);
      } catch (ex) { CF.flash(ex, true); }
    };
  }
  function start() {
    bind();
    setTimeout(async () => {
      try { await CF.boot(title); await refresh(); }
      catch (e) { CF.flash(e, true); }
    }, 50);
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
  else start();
})();
