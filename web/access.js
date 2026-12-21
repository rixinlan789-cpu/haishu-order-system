const glyph = (path) =>
  '<svg aria-hidden="true" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round">' +
  path +
  "</svg>";
function loginDemo(admin = null) {
  const staff = glyph(
      '<circle cx="12" cy="7.5" r="4"/><path d="M4 21v-2a8 6 0 0 1 16 0v2"/>',
    ),
    manager = glyph(
      '<path d="M12 2 4 5v6q0 7 8 11 8-4 8-11V5Z M8.5 11.5l2.5 2.5 4.5-5"/>',
    ),
    arrow = glyph('<path d="m9 6 6 6-6 6"/>');
  const choice = (role, title, desc, icon) =>
    `<button class="identity" onclick="loginDemo(${role})"><i>${icon}</i><span><b>${title}</b><small>${desc}</small></span>${arrow}</button>`;
  app.className = "welcome";
  app.innerHTML = `<div class="welcome-photo" role="img" aria-label="煎蛋吐司与咖啡"></div>
 <div class="welcome-body">
 <div class="signature"><img src="/web/mark.svg" alt="海树"><strong>按时吃饭</strong></div>
 <div class="access"><div class="eyebrow">海树实业点餐下单系统</div>
 ${
   admin === null
     ? `<h1>请选择入口</h1>
 ${choice(false, "职工登录", "日常报餐、额度兑换与订单查询", staff)}
 ${boot.pilot&&!boot.office?"":choice(true, "管理员登录", "菜单、备餐统计与月度结算", manager)}
 ${choice(false, "接待申请", "集团及各单位 · 填表提交给管理员", glyph('<path d="M5 3h10l4 4v14H5z M14 3v5h5 M9 12h6 M9 16h5"/>')).replace("loginDemo(false)", "openRequest()")}
 <div class="local-note">海树实业 · 方便报餐，按时吃饭</div>`
     : `<h1>${admin ? "管理员" : "职工"}登录</h1>
 <form onsubmit="event.preventDefault();signIn(${admin})" autocomplete="off">
 <label>${admin ? "管理员账号" : "姓名"}<input id="account" required value="${admin ? "" : boot.demo?"林小满":""}" autocomplete="off"></label>
 <label>${admin ? "密码" : "手机号后四位"}<input id="pwd" type="password" required autocomplete="off" ${admin ? "" : 'inputmode="numeric" maxlength="4"'} placeholder="${admin ? "请输入管理员密码" : "请输入 4 位数字"}"></label>
 <small class="example">${admin ? "使用分配的管理员账号" : boot.demo?"测试职工 林小满 · 尾号 1234 或 5678":"请输入已登记手机的后四位"}</small>
 ${admin?"":'<label class="trustDevice"><input id="remember" type="checkbox" style="width:auto"> 个人设备保持登录 7 天</label>'}
 <div id="err" role="alert"></div>
 <button class="primary wide">登录并进入${admin ? "管理后台" : "报餐页"}</button></form>
 <button class="link wide" onclick="loginDemo()">切换登录身份</button>`
 }
 </div></div>`;
  scrollTo(0, 0);
}

const orgs = [
  "广西弘泰供应链有限公司",
  "广西海树物资有限公司",
  "广西海树实业有限公司",
];
const field = (id, label, value = "", extra = "") =>
  "<label>" +
  label +
  '<input maxlength="100" id="' +
  id +
  '" value="' +
  esc(value) +
  '" ' +
  extra +
  "></label>";
const val = (id) => $(id).value.trim();
function openRequest() {
  app.className = "request-page";
  app.innerHTML =
    "<header>" +
    btn("返回登录", "loginDemo()", "right") +
    '<img src="/web/mark.svg" alt="海树"><strong>按时吃饭</strong><h2>接待申请</h2><small>集团及各单位均可填写，无需职工账号</small></header>' +
    '<form id="requestForm"><article><h3>申请信息</h3><p class="note">提交后由管理员处理。测试期间仅填写虚构资料。</p>' +
    field(
      "org",
      "申请单位",
      "",
      'list="orgs" required placeholder="选择或直接输入集团、公司全称"',
    ) +
    '<datalist id="orgs">' +
    orgs.map((x) => '<option value="' + x + '">').join("") +
    "</datalist>" +
    field("dept", "申请部门", "", 'required placeholder="请输入部门名称"') +
    '<div class="guestfields">' +
    field("agent", "业务经办人", "", "required") +
    field("contact", "联系电话", "", 'type="tel" required') +
    "</div>" +
    field(
      "applied",
      "申请日期",
      boot.today,
      'type="date" required',
    ) +
    field(
      "visit",
      "接待日期",
      add(boot.today,1),
      'type="date" required',
    ) +
    '<label>接待类型<select id="category"><option>商务</option><option>外事</option><option>业务需要</option></select></label><label>接待事由<textarea id="cause" required maxlength="300" placeholder="来访目的及接待安排"></textarea></label></article>' +
    '<article><h3>接待对象<span class="right" id="count"></span></h3><div id="visitors"></div>' +
    btn("＋ 添加来宾", "addVisitor()", "wide") +
    "<small>原表每页 8 人，超出自动分表。</small></article>" +
    "<article><h3>接待安排</h3>" +
    field("escort", "陪同人员", "", 'placeholder="多人用顿号分隔"') +
    '<div class="guestfields"><label>餐次<select id="which"><option>午餐</option><option>早餐</option><option>其他</option><option>不安排用餐</option></select></label>' +
    field(
      "diners",
      "用餐总人数",
      "1",
      'type="number" min="0" max="9999" required',
    ) +
    "</div><small>含实际参加用餐的陪同人员，请核对总数。</small>" +
    field("venue", "接待用餐地点", "公司饭堂") +
    '<label>是否安排住宿<select id="stay" onchange="stayChanged()"><option>否</option><option>是</option></select></label><div id="rooms" hidden>' +
    field("hotel", "住宿地点 / 客房安排") +
    "</div>" +
    '<p class="note">请按所在单位要求先申请、经审批后再实施。提交不会自动计入备餐或费用。</p><button type="submit" class="primary wide">提交给管理员</button></article></form>';
  $("requestForm").onsubmit = submitRequest;
  $("requestForm").querySelector("button.wide").type = "button";
  $("which").onchange = () => {
    let no = val("which") === "不安排用餐";
    $("diners").disabled = no;
    $("venue").disabled = no;
    $("diners").value = no ? 0 : document.querySelectorAll(".visitor").length;
  };
  addVisitor();
  scrollTo(0, 0);
}
function stayChanged() {
  let yes = val("stay") === "是";
  $("rooms").hidden = !yes;
  $("hotel").required = yes;
}
function refreshVisitors() {
  let vs = [...document.querySelectorAll(".visitor")];
  vs.forEach((row, i) => {
    row.querySelector("b").textContent = "来宾 " + (i + 1);
    row.querySelector("button").disabled = vs.length === 1;
  });
  $("count").textContent = vs.length + " 人";
  if (!$("diners").disabled) $("diners").value = vs.length;
}
function addVisitor() {
  let row = document.createElement("div");
  row.className = "visitor";
  row.innerHTML =
    '<button type="button" class="right link" onclick="this.parentNode.remove();refreshVisitors()">移除</button><b></b><div class="guestfields"><label>姓名<input required maxlength="32"></label><label>性别<select><option value="">未填</option><option>男</option><option>女</option></select></label></div><label>工作单位<input required maxlength="100"></label><label>职务<input maxlength="48"></label>';
  let prev = $("visitors").lastElementChild;
  row.querySelectorAll("input")[1].value = prev
    ? prev.querySelectorAll("input")[1].value
    : "";
  $("visitors").append(row);
  refreshVisitors();
}
