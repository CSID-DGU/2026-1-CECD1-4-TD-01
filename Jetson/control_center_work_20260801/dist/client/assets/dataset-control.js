(() => {
  if (document.getElementById("onmom-dataset-control")) return;

  const box = document.createElement("section");
  box.id = "onmom-dataset-control";
  box.innerHTML = `
    <div class="odc-head">
      <div><strong>상담 테스트</strong><small>수면 코치 데이터와 능동 발화</small></div>
      <button type="button" aria-label="접기">−</button>
    </div>
    <div class="odc-body">
      <label>활성 데이터셋<select class="odc-dataset" aria-label="상담 데이터셋 선택"></select></label>
      <p class="odc-status" role="status">불러오는 중...</p>
      <p class="odc-note"></p>
      <div class="odc-divider"></div>
      <label>강제 테스트 시나리오<select class="odc-scenario" aria-label="능동 발화 시나리오 선택"></select></label>
      <button class="odc-run" type="button">선택한 능동 발화 테스트</button>
      <p class="odc-test-status" role="status">실제 시간을 기다리지 않고 현재 상담 세션으로 보냅니다.</p>
    </div>`;
  const loading = document.createElement("div");
  loading.id = "onmom-dataset-loading";
  loading.hidden = true;
  loading.setAttribute("role", "status");
  loading.setAttribute("aria-live", "polite");
  loading.innerHTML = `
    <div class="odl-card">
      <span class="odl-spinner" aria-hidden="true"></span>
      <strong>시나리오 분석 중...</strong>
      <small class="odl-detail"></small>
    </div>`;
  document.body.append(box, loading);

  const body = box.querySelector(".odc-body");
  const toggle = box.querySelector(".odc-head button");
  const dataset = box.querySelector(".odc-dataset");
  const scenario = box.querySelector(".odc-scenario");
  const run = box.querySelector(".odc-run");
  const status = box.querySelector(".odc-status");
  const note = box.querySelector(".odc-note");
  const testStatus = box.querySelector(".odc-test-status");
  const loadingDetail = loading.querySelector(".odl-detail");

  const setAnalyzing = (busy, label = "") => {
    loading.hidden = !busy;
    loadingDetail.textContent = busy ? `${label} 데이터를 분석하고 있습니다.` : "";
    document.body.setAttribute("aria-busy", String(busy));
  };

  const request = async (path, options) => {
    const response = await fetch(path, options);
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || data.detail || "request failed");
    return data;
  };

  const loadDatasets = async () => {
    dataset.disabled = true;
    status.textContent = "불러오는 중...";
    try {
      const data = await request("/api/counseling/datasets");
      const active = data.active_dataset || {};
      dataset.replaceChildren();
      for (const item of Array.isArray(data.datasets) ? data.datasets : []) {
        const option = document.createElement("option");
        option.value = item.id;
        option.textContent = item.label || item.id;
        option.selected = item.id === active.id;
        dataset.append(option);
      }
      status.textContent = `${active.label || active.id || "없음"} 활성`;
      note.textContent = active.id === "default"
        ? "실데이터 모니터링 중"
        : "합성 시나리오 선택됨 · 자동 능동 발화 차단";
      note.dataset.scenario = active.id === "default" ? "false" : "true";
    } catch (error) {
      status.textContent = "데이터셋을 불러오지 못했습니다.";
      note.textContent = error.message;
    } finally {
      dataset.disabled = false;
    }
  };

  const loadScenarios = async () => {
    scenario.disabled = true;
    run.disabled = true;
    try {
      const data = await request("/api/counseling/policy");
      scenario.replaceChildren();
      for (const item of Array.isArray(data.test_scenarios) ? data.test_scenarios : []) {
        const option = document.createElement("option");
        option.value = item.id;
        option.textContent = item.label || item.id;
        option.title = item.description || "";
        scenario.append(option);
      }
      if (!scenario.options.length) throw new Error("사용 가능한 테스트가 없습니다.");
      scenario.value = Array.from(scenario.options).some(item => item.value === "bedtime_light")
        ? "bedtime_light"
        : scenario.options[0].value;
      scenario.disabled = false;
      run.disabled = false;
    } catch (error) {
      testStatus.textContent = `테스트 목록 오류: ${error.message}`;
    }
  };

  dataset.addEventListener("change", async () => {
    const label = dataset.options[dataset.selectedIndex]?.textContent || dataset.value;
    dataset.disabled = true;
    status.textContent = "변경 중...";
    setAnalyzing(true, label);
    try {
      await request("/api/counseling/datasets/select", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ dataset_id: dataset.value }),
      });
      await loadDatasets();
    } catch (error) {
      status.textContent = "변경하지 못했습니다.";
      note.textContent = error.message;
      dataset.disabled = false;
    } finally {
      setAnalyzing(false);
    }
  });

  run.addEventListener("click", async () => {
    const label = scenario.options[scenario.selectedIndex]?.textContent || scenario.value;
    if (!window.confirm(`${label} 테스트를 현재 상담 세션으로 보내시겠습니까?`)) return;
    run.disabled = true;
    testStatus.textContent = "LLM이 능동 대화 문장을 만드는 중...";
    try {
      const data = await request("/api/counseling/proactive-test", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ scenario: scenario.value }),
      });
      const delivery = data.delivery || {};
      testStatus.textContent = delivery.created
        ? `전달 완료: ${delivery.text || delivery.event_id}`
        : "동일한 테스트가 이미 대기 중입니다.";
    } catch (error) {
      testStatus.textContent = `테스트 실패: ${error.message}`;
    } finally {
      run.disabled = false;
    }
  });

  toggle.addEventListener("click", () => {
    const collapsed = body.hidden = !body.hidden;
    toggle.textContent = collapsed ? "+" : "−";
    toggle.setAttribute("aria-label", collapsed ? "펼치기" : "접기");
  });

  loadDatasets();
  loadScenarios();
})();
