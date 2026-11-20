/* Only anonymous stimuli are embedded here. No answers, model distances or IDs. */
(() => {
  "use strict";
  const data = COHORT_REVIEW_DATA;
  let index = 0;
  const byId = id => document.getElementById(id);
  function selectClip(side, cohort) {
    const selector = byId(`clips-${side}`), video = byId(`video-${side}`);
    const clip = cohort.clips[Number(selector.value)];
    video.pause();
    video.src = clip.src;
    video.load();
  }
  function showCohort(side, cohortId) {
    const cohort = data.cohorts[cohortId], selector = byId(`clips-${side}`);
    selector.replaceChildren();
    cohort.clips.forEach((clip, i) => {
      const option = document.createElement("option");
      option.value = String(i);
      option.textContent = `第 ${i + 1} 球`;
      selector.append(option);
    });
    byId(`count-${side}`).textContent = `共 ${cohort.clips.length} 球，請逐支觀看`;
    selector.onchange = () => selectClip(side, cohort);
    selectClip(side, cohort);
  }
  function draw() {
    const q = data.questions[index], video = byId("query");
    byId("question").textContent = `${q.question_id} · 第 ${index + 1}／${data.questions.length} 題`;
    video.pause();
    video.src = data.queries[q.case_id].src;
    video.load();
    showCohort("a", q.A);
    showCohort("b", q.B);
    byId("previous").disabled = index === 0;
    byId("next").disabled = index === data.questions.length - 1;
  }
  byId("previous").onclick = () => { if (index > 0) { index--; draw(); } };
  byId("next").onclick = () => { if (index + 1 < data.questions.length) { index++; draw(); } };
  byId("review-id").textContent = `覆核版本：${data.review_id}`;
  draw();
})();
