function mergeFrameSnapshots(results) {
  const frames = (results || []).filter(item => item && item.result && !item.error);
  if (!frames.length) return null;
  const job = frames.find(item => item.frameId === 0 && item.result.isJob)
    || frames.find(item => item.result.isJob)
    || frames.find(item => item.frameId === 0)
    || frames[0];
  const form = frames.find(item => item.result.hasForm);
  const snap = Object.assign({}, job.result);
  snap.frameId = job.frameId;
  if (!form || form.frameId === job.frameId) return snap;
  snap.hasForm = true;
  snap.part = 'application';
  snap.questions = form.result.questions || [];
  snap.fields = form.result.fields || [];
  snap.formSource = form.result.formSource || 'frame';
  snap.frameId = form.frameId;
  return snap;
}

function fillTarget(tabId, frameId) {
  const target = { tabId };
  if (Number.isInteger(frameId) && frameId > 0) target.frameIds = [frameId];
  return target;
}
