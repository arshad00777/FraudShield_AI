const $ = id => document.getElementById(id);
const fmt = new Intl.NumberFormat("en-IN");
const money = new Intl.NumberFormat("en-IN",{style:"currency",currency:"INR",maximumFractionDigits:0});
const pct = p => (p*100).toFixed(1)+"%";
const esc = value => String(value ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const state = {view:"overview",offset:0,limit:12,total:0,stream:null,loading:false,refreshing:false,refreshAgain:false};
let toastTimer;
function toast(message){$("toast").textContent=message;$("toast").hidden=false;clearTimeout(toastTimer);toastTimer=setTimeout(()=>$("toast").hidden=true,3500)}
function showError(message){$("error").textContent=message;$("error").hidden=false}
function clearError(){$("error").hidden=true}
function connection(ok){$("server-dot").className="dot "+(ok?"green":"red");$("server-label").textContent=ok?"Server online":"Server offline"}
async function api(url, options={}){
  const response=await fetch(url,{...options,headers:{"Content-Type":"application/json",...(options.headers||{})}});
  if(!response.ok){let detail;try{detail=(await response.json()).detail}catch{};throw new Error(Array.isArray(detail)?detail.map(x=>x.loc.join(".")+": "+x.msg).join("; "):detail||("HTTP "+response.status))}
  return response.json()
}
function renderSummary(s){
  $("metric-total").textContent=fmt.format(s.total);$("metric-flagged").textContent=fmt.format(s.flagged);
  $("metric-pending").textContent=fmt.format(s.pending_alerts);$("metric-value").textContent=money.format(s.flagged_amount);
  $("metric-rate").textContent=s.flag_rate+"% of total payments";$("nav-count").textContent=s.pending_alerts;
  const max=Math.max(1,...s.trend.map(t=>t.total));
  $("activity-chart").innerHTML=s.trend.map(t=>'<div class="bar-group" title="'+esc(t.hour.replace("T"," ")+" UTC: "+t.total+" total, "+t.flagged+" flagged")+'"><div class="bar blue" style="height:'+100*t.total/max+'%"></div><div class="bar orange-bg" style="height:'+100*t.flagged/max+'%"></div></div>').join("");
  $("chart-axis").innerHTML=[0,6,12,18,23].map(i=>'<span>'+esc(s.trend[i].hour.slice(11))+':00</span>').join("");
  $("channel-chart").innerHTML=s.channels.length?s.channels.map(c=>'<div><div class="channel-head"><span>'+esc(c.channel)+'</span><span>'+c.flagged+' / '+c.total+' flagged</span></div><div class="track"><span style="width:'+100*c.flagged/Math.max(1,c.total)+'%"></span></div></div>').join(""):"<p>No transactions yet.</p>";
}
function renderTransactions(res){
  state.total=res.total;
  $("table-count").textContent=fmt.format(res.total)+" results";
  $("range").textContent=res.total?(res.offset+1)+"–"+Math.min(res.offset+res.limit,res.total)+" of "+res.total:"0 transactions";
  $("prev").disabled=state.offset===0;$("next").disabled=state.offset+state.limit>=state.total;
  $("txn-body").innerHTML=res.items.length?res.items.map(t=>{
    const status=t.review_status==="Confirmed fraud"?"review-confirmed":t.review_status==="Legitimate"?"review-legitimate":"";
    return '<tr><td><span class="txn-id">'+esc(t.id)+'</span><span class="subtext">'+esc(t.customer_id)+'</span></td><td>'+esc(t.channel)+'<span class="subtext">'+esc(t.merchant)+'</span></td><td><strong>'+money.format(t.amount)+'</strong></td><td><span class="risk-pill risk-'+esc(t.risk_level.toLowerCase())+'">'+t.risk_score.toFixed(1)+' · '+esc(t.risk_level)+'</span></td><td><span class="review-pill '+status+'">'+esc(t.review_status)+'</span></td><td>'+esc(new Date(t.created_at).toLocaleString("en-IN",{day:"numeric",month:"short",hour:"2-digit",minute:"2-digit"}))+'</td><td><button class="inspect" data-id="'+esc(t.id)+'" aria-label="Inspect '+esc(t.id)+'">›</button></td></tr>';
  }).join(""):'<tr><td colspan="7">No matching transactions.</td></tr>';
}
function renderModels(m){
  $("model-summary").innerHTML='<h2>Model evaluation · synthetic holdout data</h2><div class="summary-grid">'+[
    ["Training samples",fmt.format(m.train_samples)],["Test samples",fmt.format(m.test_samples)],["Fraud prevalence",pct(m.fraud_prevalence)],["Primary model",m.primary_model],
    ["Flagging threshold",pct(m.threshold)],["Anomaly detector",m.anomaly_model],["Resampling / weighting",m.balance_method],["Explanation method",m.explanation_method],["Mode",m.advanced?"Advanced":"Standard"]
  ].map(([a,b])=>'<div><small>'+esc(a)+'</small>'+esc(b)+'</div>').join("")+'</div>';
  $("model-cards").innerHTML=m.metrics.map(mm=>'<article class="panel model-card"><div class="section-heading"><h2>'+esc(mm.model)+'</h2>'+(mm.model===m.primary_model?'<span class="status-pill">Primary</span>':'')+'</div>'+[
    ["Precision",mm.precision],["Recall",mm.recall],["F1 score",mm.f1],["Average precision (PR-AUC)",mm.pr_auc],["ROC-AUC",mm.roc_auc],["Accuracy",mm.accuracy]
  ].map(([n,v])=>'<div class="model-stat"><span>'+n+'</span><strong>'+pct(v)+'</strong></div>').join("")+
  '<p class="subtext">Confusion matrix (held-out, threshold '+pct(m.threshold)+')</p><div class="matrix">'+[[mm.confusion_matrix[0][0],"True negatives"],[mm.confusion_matrix[0][1],"False positives"],[mm.confusion_matrix[1][0],"False negatives"],[mm.confusion_matrix[1][1],"True positives"]].map(([v,l])=>'<div>'+v+'<small>'+l+'</small></div>').join("")+'</div></article>').join("");
}
async function refresh(){
  if(state.refreshing){state.refreshAgain=true;return}
  state.refreshing=true;
  try{
    const query=new URLSearchParams({search:$("search").value,filter:$("status-filter").value,channel:$("channel-filter").value,limit:state.limit,offset:state.offset});
    const [summary,tx]=await Promise.all([api("/api/summary"),api("/api/transactions?"+query)]);
    renderSummary(summary);renderTransactions(tx);connection(true);clearError();$("last-update").textContent="Updated "+new Date().toLocaleTimeString("en-IN");
    if(state.view==="models")renderModels(await api("/api/model"));
  }catch(e){connection(false);showError("Could not load data: "+e.message+". Check that the FastAPI server is running.")}
  finally{state.refreshing=false;if(state.refreshAgain){state.refreshAgain=false;refresh()}}
}
function setView(view){
  state.view=view;state.offset=0;
  document.querySelectorAll(".nav-link").forEach(b=>b.classList.toggle("active",b.dataset.view===view));
  const names={overview:"Risk overview",transactions:"Transactions",alerts:"Alert queue",models:"Model performance"};
  $("heading").textContent=names[view];$("breadcrumb").textContent="Operations / "+({overview:"Overview",transactions:"Transactions",alerts:"Alerts",models:"Models"}[view]);
  $("overview").hidden=view!=="overview";$("transactions-panel").hidden=view==="models";$("models").hidden=view!=="models";
  $("table-heading").textContent=view==="alerts"?"Pending fraud alerts":view==="overview"?"Recent transactions":"Transaction history";
  $("subtitle").textContent=({overview:"Monitor simulated payments and investigate potentially suspicious activity.",transactions:"Search, filter and inspect the transaction ledger.",alerts:"Investigate flagged payments and record a review decision.",models:"Compare machine learning models on the held-out synthetic test set."}[view]);
  $("status-filter").value=view==="alerts"?"pending":"all";$("search").value="";$("channel-filter").value="";
  refresh()
}
async function generate(count){
  if(state.loading)return;state.loading=true;
  $("sim-once").disabled=true;
  try{const result=await api("/api/simulate",{method:"POST",body:JSON.stringify({count,mode:$("sim-mode").value})});state.offset=0;await refresh();toast(result.created+" simulated payment"+(result.created===1?"":"s")+" scored")}
  catch(e){showError("Simulation failed: "+e.message);stopStream()}
  finally{state.loading=false;$("sim-once").disabled=false}
}
function stopStream(){clearInterval(state.stream);state.stream=null;$("sim-start").textContent="▶ Start stream";$("sim-dot").className="dot"}
function toggleStream(){if(state.stream){stopStream();toast("Simulation paused");return};$("sim-start").textContent="■ Stop stream";$("sim-dot").className="dot green";generate(1);state.stream=setInterval(()=>generate(1),4000)}
async function openDetail(id){
  try{const t=await api("/api/transactions/"+encodeURIComponent(id));renderDetail(t);if(!$("detail-dialog").open)$("detail-dialog").showModal()}
  catch(e){showError("Can't open transaction: "+e.message)}
}
function renderDetail(t){
  $("detail-title").textContent=t.id;
  const props=[["Customer",t.customer_id],["Amount",money.format(t.amount)],["Channel",t.channel],["Merchant",t.merchant],["Transactions / hour",t.transactions_1h],["Location distance",t.distance_km+" km"],["Failed attempts",t.failed_attempts],["Account age",t.account_age_days+" days"],["New device",t.new_device?"Yes":"No"],["International",t.international?"Yes":"No"],["Source",t.source],["Review status",t.review_status]];
  $("detail-content").innerHTML='<div class="detail-scores"><div class="detail-score"><small>Model risk score · '+esc(t.model)+'</small><strong class="orange">'+t.risk_score.toFixed(1)+' / 100</strong><span class="risk-pill risk-'+esc(t.risk_level.toLowerCase())+'">'+esc(t.risk_level)+' risk'+(t.flagged?" · flagged":"")+'</span></div><div class="detail-score"><small>Isolation Forest anomaly</small><strong>'+t.anomaly_score.toFixed(1)+' / 100</strong><small>Relative anomaly score</small></div></div><div class="detail-grid">'+props.map(([k,v])=>'<div><small>'+esc(k)+'</small>'+esc(v)+'</div>').join("")+'</div><h3>Top score drivers</h3><p class="subtext">'+esc(t.explanation_method)+' · positive values raise the estimated score relative to the reference; percentage-point impacts are not causal.</p>'+t.factors.map(f=>'<div class="driver"><span>'+esc(f.feature)+'</span><strong class="'+(f.impact>=0?"up":"down")+'">'+(f.impact>=0?"+":"")+f.impact.toFixed(1)+' pp</strong></div>').join("")+'<p class="form-note">Synthetic label: '+(t.synthetic_label===null?"Not provided":t.synthetic_label?"Fraud":"Legitimate")+'. Analyst status is separate from model predictions and synthetic labels.</p><div class="dialog-actions"><button class="btn secondary" data-review="Pending">Mark pending</button><button class="btn secondary" data-review="Legitimate">Mark legitimate</button><button class="btn primary" data-review="Confirmed fraud">Confirm fraud</button></div>';
  $("detail-content").querySelectorAll("[data-review]").forEach(b=>b.onclick=async()=>{
    try{const updated=await api("/api/transactions/"+encodeURIComponent(t.id)+"/review",{method:"PATCH",body:JSON.stringify({status:b.dataset.review})});renderDetail(updated);await refresh();toast("Review status saved")}
    catch(e){toast("Review failed: "+e.message)}
  })
}
document.querySelectorAll(".nav-link").forEach(b=>b.addEventListener("click",()=>setView(b.dataset.view)));
$("sim-start").addEventListener("click",toggleStream);$("sim-once").addEventListener("click",()=>generate(5));
$("export").addEventListener("click",()=>{location.href="/api/transactions/export"});
$("new-txn").addEventListener("click",()=>$("new-dialog").showModal());
document.querySelectorAll("[data-close]").forEach(b=>b.addEventListener("click",()=>$(b.dataset.close).close()));
$("txn-body").addEventListener("click",e=>{const b=e.target.closest("[data-id]");if(b)openDetail(b.dataset.id)});
$("prev").addEventListener("click",()=>{state.offset=Math.max(0,state.offset-state.limit);refresh()});
$("next").addEventListener("click",()=>{state.offset+=state.limit;refresh()});
for(const id of ["status-filter","channel-filter"])$(id).addEventListener("change",()=>{state.offset=0;refresh()});
let searchTimer;$("search").addEventListener("input",()=>{clearTimeout(searchTimer);searchTimer=setTimeout(()=>{state.offset=0;refresh()},250)});
$("txn-form").addEventListener("submit",async e=>{
  e.preventDefault();const fields=new FormData(e.target);const data=Object.fromEntries(fields);
  for(const k of ["amount","transactions_1h","distance_km","failed_attempts","account_age_days","hour"])data[k]=Number(data[k]);
  for(const k of ["new_device","international"])data[k]=fields.has(k);
  $("submit-txn").disabled=true;
  try{const t=await api("/api/transactions",{method:"POST",body:JSON.stringify(data)});$("new-dialog").close();state.offset=0;await refresh();renderDetail(t);$("detail-dialog").showModal();toast("Transaction scored and saved")}
  catch(e){toast("Analysis failed: "+e.message)}finally{$("submit-txn").disabled=false}
});
refresh();setInterval(refresh,8000);
