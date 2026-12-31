// Run from the project root with Node and the Codex spreadsheet runtime packages.
// Optional arguments: path to catalog.json and path to the destination .xlsx.
import assert from "node:assert/strict";
import fs from "node:fs/promises";
import path from "node:path";
import { homedir } from "node:os";
import { createRequire } from "node:module";
import { pathToFileURL } from "node:url";
import { createHash } from "node:crypto";

// Load the bundled packages read-only. No project-wide npm installation needed.
const modules = process.env.CODEX_NODE_MODULES || path.resolve(path.dirname(process.execPath),"../node_modules");
const fallback = path.join(homedir(),".cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules");
const dir = await fs.stat(path.join(modules,"@oai/artifact-tool")).then(()=>modules,()=>fallback);
const require = createRequire(path.resolve(dir,"../catalog-loader.cjs"));
const { Workbook, FileBlob, SpreadsheetFile } = await import(pathToFileURL(require.resolve("@oai/artifact-tool")));
const sharp = require("sharp");
const JSZip = require("jszip");
const xml = require("xml-js");

const source = path.resolve(process.argv[2] || "data/catalog.json");
const out = path.resolve(process.argv[3] || "outputs/中国国家博物馆藏品明细.xlsx");
const work = path.resolve(".qa/xlsx");
await fs.mkdir(work, { recursive: true });
const staged = path.join(work, "export.xlsx");
const catalogText = await fs.readFile(source, "utf8");
const records = JSON.parse(catalogText);
const parts = records.flatMap(a => a.parts.map(p => ({ a, p })));
const photos = records.flatMap(a => [
  ...a.images.map(i => ({ a, i, type: "整体图" })),
  ...a.parts.map(p => ({ a, p, i: p.image, type: p.image.crop ? "原图裁剪" : "独立特写" })),
]);
const excerpts = a => [...a.passages,...(a.measurements || []).map(m => ({...m,text:m.label+m.value}))];
const passages = records.flatMap(excerpts);
const sources = records.flatMap(a => {
  const refs = new Map();
  for (const v of excerpts(a)) {
    if (!refs.has(v.url)) refs.set(v.url, {a, title:v.title, texts:[], url:v.url});
    const entry = refs.get(v.url);
    if (!v.label) assert.equal(v.title, entry.title);
    entry.texts.push(v.text);
  }
  for (const p of a.parts) assert(refs.has(p.url),p.id);
  return [...refs.values()];
});
const countUnique = items => new Set(items).size;
const digest = data => createHash("sha256").update(data).digest("hex");
const filePath = file => "data/" + file;
const list = strings => strings.join("、") || null;
const metadata = new Map();
assert(records.length && records.every(a => a.museum === "中国国家博物馆" && a.parts.length && a.images.length && a.passages.length));
assert.equal(countUnique(records.map(a => a.id)), records.length);
assert.equal(countUnique(parts.map(({ p }) => p.id)), parts.length);
assert.equal(countUnique(photos.map(({ i }) => i.file)), photos.length);
for (const { a, p, i } of photos) {
  assert(/^nmc\/[\w.-]+$/.test(i.file), i.file);
  const photo = sharp(path.join(path.dirname(source), i.file));
  const { width, height } = await photo.metadata();
  if (i.crop) {
    const [x, y, r, b] = i.crop;
    const parent = a.images.find(parent => parent.file === i.original);
    assert(parent && parent.source === i.source, i.file);
    const full = metadata.get(parent.file);
    assert([x,y,r,b].every(Number.isInteger) && x >= 0 && y >= 0 && r <= full.width && b <= full.height);
    assert.deepEqual([r-x,b-y], [width,height], i.file);
  }
  const thumb = (p || a.images[0] === i)
    ? await photo.rotate().resize({width: 320, height: 224, fit: "inside", withoutEnlargement: true})
        .flatten({background: "#fff"}).jpeg({quality: 90}).toBuffer({resolveWithObject: true})
    : null;
  metadata.set(i.file, { width, height, thumb });
}

const names = ["文物总览","元数据明细","部位详细介绍","图片资源清单","数据来源","数据统计"];
const book = Workbook.create({ defaultFont: "Helvetica Neue" });
const sheets = names.map(n => book.worksheets.add(n));
const ink = "#173D3C", green = "#22645F", bronze = "#875321", sub = "#495F60";
const body = { name: "Helvetica Neue", size: 10, color: "#243936" };
const font = options => ({ ...body, ...options });
const letter = i => String.fromCharCode(65 + i);
const expected = names.map(() => new Map());
const media = names.map(() => new Map());
const link = (url, label) => {
  assert(/^https?:\/\//.test(url) && url.length < 256 && !url.includes('"'), url);
  return { formula: '=HYPERLINK("' + url + '","' + label.replaceAll('"','""') + '")', value: label };
};
function put(index, addr, data) {
  const cell = sheets[index].getRange(addr);
  if (data?.formula) {
    cell.formulas = [[data.formula]];
    if (data.formula.startsWith("=HYPERLINK")) {
      cell.format.font = font({ color: "#176078", underline: "single" });
      cell.format.horizontalAlignment = "center";
    }
  } else {
    assert(data !== undefined && !String(data).startsWith("="), addr);
    cell.values = [[data]];
  }
  expected[index].set(addr, data);
}
function setup(index, widths) {
  const sheet = sheets[index];
  const last = letter(widths.length);
  sheet.showGridLines = false;
  sheet.getRange("A1").format.columnWidth = 2;
  widths.forEach((w,j) => sheet.getCell(0,j+1).format.columnWidthPx = w);
  sheet.getRange("A1").format.rowHeightPx = 10;
  sheet.getRange("A4").format.rowHeightPx = 9;
  put(index,"B2","中国国家博物馆藏品");
  put(index,"B3",sheet.name);
  const title = sheet.getRange("B2:" + last + "2");
  title.format = { font: font({ size: 14, bold: true, color: ink }), verticalAlignment: "center",
                   borders: { bottom: { style: "thin", color: "#9FBDB8" } } };
  title.format.rowHeightPx = 34;
  sheet.getRange("B3").format = { font:font({color:bronze,bold:true}), verticalAlignment: "center", rowHeightPx: 26 };
  if (index !== 5) {
    sheet.freezePanes.freezeRows(5);
    sheet.freezePanes.freezeColumns(index === 0 || index === 2 ? 3 : 2);
  }
}
function header(range) {
  range.format = { fill: ink, font: font({bold:true, color:"#FFFFFF"}), wrapText: true,
    verticalAlignment: "center", horizontalAlignment: "center", rowHeightPx: 36,
    borders: { insideVertical: { style:"thin", color:"#FFFFFF" } } };
}
function rowHeight(row, widths, min) {
  const lines = row.map((item,j) => String(item?.value ?? item ?? "").split("\n").reduce((n,s) => {
    const length = Array.from(s).reduce((len,c) => len + (c.charCodeAt(0) < 128 ? 8 : 15), 0);
    return n + Math.max(1, Math.ceil(length / (widths[j] - 17)));
  }, 0));
  const px = Math.max(min, 22*Math.max(...lines) + 16);
  assert(px < 540, "请加宽长文本列");
  return px;
}
function table(index, id, titles, widths, rows, min, photoFiles, numeric=[]) {
  const sheet = sheets[index], end = 5 + rows.length, last = letter(widths.length);
  assert.equal(widths.length,titles.length);
  setup(index,widths);
  const heading = sheet.getRange("B5:" + last + "5");
  heading.values = [titles];
  // Embedded photographs move with their rows but do not collapse when hidden.
  // Keep the galleries in reading order. Filter the linked text tables instead.
  if (photoFiles) {
    put(index,"C3",index===0?"请在元数据明细中筛选":"请在图片资源清单中筛选");
    sheet.getRange("C3").format.font = font({color:sub,italic:true});
    sheet.getRange("C3").format.verticalAlignment="center";
  } else {
    const table = sheet.tables.add("B5:" + last + end, true, id);
    table.style = "TableStyleLight1";
    table.showFilterButton = true;
  }
  header(heading);
  const data = sheet.getRange("B6:" + last + end);
  data.format = { font: body, wrapText: true, verticalAlignment: "center", horizontalAlignment: "left" };
  for (const c of numeric) {
    const rng = sheet.getRange(c + "6:" + c + end);
    rng.setNumberFormat("#,##0");
    rng.format.horizontalAlignment = "right";
  }
  rows.forEach((row,k) => {
    assert.equal(row.length, widths.length);
    const n = 6+k, h = rowHeight(row,widths,min);
    const band = sheet.getRange("B" + n + ":" + last + n);
    band.format.rowHeightPx = h;
    band.format.fill = k % 2 ? "#F1F6F5" : "#FFFFFF";
    row.forEach((v,j) => put(index,letter(j+1)+n,v));
    sheet.getRange((photoFiles?"C":"B")+n).format.font = font({bold:true,color:ink});
    if (photoFiles) {
      const file = photoFiles[k], {thumb} = metadata.get(file);
      const w = Math.round(thumb.info.width/2), t = Math.round(thumb.info.height/2);
      const x = Math.floor((widths[0]-w)/2), y = Math.floor((h-t)/2);
      const point = (dx,dy) => ({row:n-1,col:1,colOffsetPx:x+dx,rowOffsetPx:y+dy});
      sheet.images.add({dataUrl: "data:image/jpeg;base64," + thumb.data.toString("base64"),
        alt: file, anchor: {from:point(0,0),to:point(w,t)}});
      media[index].set(n,digest(thumb.data));
    }
  });
}

const jump = (index, targetColumn, keyColumn, row, count, label) => ({
  formula: `=HYPERLINK("#'${names[index]}'!C"&(5+MATCH($${keyColumn}${row},'${names[index]}'!$${targetColumn}$6:$${targetColumn}$${5+count},0)),"${label}")`,
  value:label,
});
table(2,"ObjectParts",
  ["部位图","文物名称","部位名称","详细讲解","特征标签","图片类型","资料链接","部位图片路径","文物编号","部位编号"],
  [193,178,146,420,160,115,114,252,146,180],
  parts.map(({a,p}) => [null,a.name,p.name,p.text,list(p.tags),p.image.crop?"原图裁剪":"独立特写",
    link(p.url,"藏品资料"),filePath(p.image.file),a.id,p.id]),132,parts.map(({p})=>p.image.file));
const partIds = "'部位详细介绍'!$J$6:$J$" + (5+parts.length);
table(0,"Gallery",
  ["整体图","文物名称","部位索引","朝代","材质","类别","整体介绍","部位数","资料链接","整体图片路径","文物编号"],
  [193,180,114,114,113,112,405,96,114,234,157],
  records.map((a,j) => [null,a.name,
    jump(2,"J","L",j+6,parts.length,"查看部位"),
    a.dynasty,a.material,a.category,a.summary,
    { formula:`=COUNTIF(${partIds},$L${6+j})`,value:a.parts.length },
    link(a.passages[0].url,"藏品资料"),filePath(a.images[0].file),a.id]),132,records.map(a=>a.images[0].file),["I"]);
table(1,"ObjectRecords",
  ["文物名称","图册","朝代","时期","材质","类别","器型","别名","尺寸及重量","出土或来源信息","用途","工艺","纹饰","标签","收藏单位","补充说明","文物编号"],
  [216,114,120,165,140,126,177,200,220,256,234,230,244,240,176,260,155],
  records.map((a,j) => [a.name,jump(0,"L","R",j+6,records.length,"查看整体"),a.dynasty,a.period,a.material,a.category,a.form,list(a.aliases),
    [a.dimensions,...(a.measurements || []).map(m => m.title+" · "+m.label+m.value)].join("\n"),
    a.origin,a.usage,a.craft,a.decoration,list(a.tags),a.museum,a.warning || null,a.id]),72);
table(3,"ImageFiles",
  ["文物名称","部位","图片类型","图片路径","图册","宽（像素）","高（像素）","原图链接","原图路径","裁剪坐标（左、上、右、下，像素）","图注","文物编号","部位编号","原图网址"],
  [215,162,120,246,114,120,120,110,237,265,239,158,184,420],
  photos.map(({a,p,i,type},j) => {
    const {width,height} = metadata.get(i.file);
    const go = p ? jump(2,"K","N",j+6,parts.length,"查看部位") : jump(0,"L","M",j+6,records.length,"查看整体");
    return [a.name,p?.name || "整体",type,filePath(i.file),go,width,height,link(i.source,"查看原图"),
      filePath(i.original || i.file),i.crop?.join(", ") || null,i.caption,a.id,p?.id || null,i.source];
  }),58,null,["G","H"]);
table(4,"References",
  ["文物名称","资料标题","来源链接","讲解资料","文物编号","来源网址","资料条数"],
  [224,284,115,448,160,470,114],
  sources.map(({a,title,texts,url}) => [a.name,title,link(url,"查看来源"),texts.join("\n"),a.id,url,texts.length]),80,null,["H"]);

setup(5,[205,110,24,162,98,24,172,98,24,160,98]);
const stats = sheets[5];
stats.getRange("B5:L"+(records.length+6)).format = {font:body,verticalAlignment:"center",rowHeightPx:28};
const counts = [
  ["文物（件）","COUNTA('元数据明细'!R6:R"+(5+records.length)+")",records.length],
  ["部位（个）","COUNTA('部位详细介绍'!K6:K"+(5+parts.length)+")",parts.length],
  ["图片（张）","COUNTA('图片资源清单'!E6:E"+(5+photos.length)+")",photos.length],
  ...["整体图","原图裁剪","独立特写"].map((type,k) => [type,
    "COUNTIF('图片资源清单'!$D$6:$D$"+(5+photos.length)+",B"+(9+k)+")", photos.filter(v=>v.type===type).length]),
  ["讲解资料（条）","SUM('数据来源'!H6:H"+(5+sources.length)+")",passages.length],
  ["来源记录（条）","COUNTA('数据来源'!G6:G"+(5+sources.length)+")",sources.length],
];
function totals(left,right,label,unit,data) {
  put(5,left+"5",label);
  put(5,right+"5",unit);
  header(stats.getRange(left+"5:"+right+"5"));
  data.forEach(([key,expr,count],k) => {
    const n=6+k;
    put(5,left+n,key);
    put(5,right+n,{formula:"="+expr,value:count});
    const value=stats.getRange(right+n);
    value.format.font=font({color:green,bold:true});
    value.format.horizontalAlignment="right";
    value.setNumberFormat("#,##0");
    if (k%2) stats.getRange(left+n+":"+right+n).format.fill = "#F1F6F5";
  });
}
totals("B","C","入库内容","数量",counts);
const chronology = "新石器时代 夏 商 西周 东周 春秋 战国 秦 汉 西汉 东汉 三国 魏晋 西晋 东晋 南北朝 北朝 北魏 东魏 西魏 北齐 北周 隋 唐 五代 宋 北宋 辽 金 南宋 元 明 清 近代".split(" ");
let summaryEnd = 5+counts.length;
for (const [left,right,label,field,column] of [["E","F","朝代","dynasty","D"],["H","I","材质","material","F"],["K","L","类别","category","G"]]) {
  const keys = [...new Set(records.map(a=>a[field]))];
  summaryEnd = Math.max(summaryEnd,5+keys.length);
  if (field==="dynasty") keys.sort((a,b)=>chronology.indexOf(a)-chronology.indexOf(b));
  else {
    const frequency = value => records.filter(a=>a[field]===value).length;
    keys.sort((a,b)=>frequency(b)-frequency(a));
  }
  const maxWidth = Math.max(168, ...keys.map(key=>key.length*15+15));
  stats.getRange(left+"1").format.columnWidthPx=maxWidth;
  totals(left,right,label,"件数",keys.map((key,k)=>[key,
    "COUNTIF('元数据明细'!$"+column+"$6:$"+column+"$"+(5+records.length)+","+left+(k+6)+")",
    records.filter(a=>a[field]===key).length]));
}
book.recalculate();
for (const [index,sheet] of sheets.entries()) {
  const view = await book.render({ sheetName:sheet.name, range:["A1:L8","A1:J8","A1:K8","A1:K9","A1:H8","A1:L"+summaryEnd][index],scale:1 });
  await fs.writeFile(path.join(work,sheet.name+".png"),new Uint8Array(await view.arrayBuffer()));
}
await (await SpreadsheetFile.exportXlsx(book)).save(staged);

// Check real saved cells, formula caches, links, freeze panes and media assignments.
const file = await SpreadsheetFile.importXlsx(await FileBlob.load(staged));
const zip = await JSZip.loadAsync(await fs.readFile(staged));
const unpack = async name => xml.xml2js(await zip.file(name).async("string"),{compact:true});
const many = x => x ? (Array.isArray(x) ? x : [x]) : [];
const tabs = (await unpack("xl/workbook.xml"))["x:workbook"]["x:sheets"]["x:sheet"];
assert.deepEqual(tabs.map(x=>x._attributes.name),names);
for (const [index,name] of names.entries()) {
  const page = file.worksheets.getItem(name);
  const key = "xl/worksheets/sheet"+(index+1)+".xml";
  const raw = (await unpack(key))["x:worksheet"];
  const fields = ["hyperlinks","printOptions","pageMargins","pageSetup","drawing","tableParts"];
  const order = Object.keys(raw).map(k=>fields.indexOf(k.slice(2))).filter(n=>n>=0);
  assert.deepEqual(order,[...order].sort((a,b)=>a-b));
  for (const field of fields) assert(many(raw["x:"+field]).length<=1);
  if (index!==5) {
    const pane=raw["x:sheetViews"]["x:sheetView"]["x:pane"]._attributes;
    assert.equal(pane.ySplit,"5");
    assert.equal(pane.xSplit,(index===0||index===2)?"3":"2");
    assert.equal(page.tables.items.length,media[index].size ? 0 : 1);
  }
  const cells = new Map();
  for (const row of many(raw["x:sheetData"]["x:row"])) for (const c of many(row["x:c"])) {
    assert.notEqual(c._attributes.t,"e",name+c._attributes.r);
    cells.set(c._attributes.r,c);
  }
  for (const [addr,v] of expected[index]) {
    const cell = cells.get(addr);
    const ref = name+"!"+addr;
    if (v?.formula) {
      assert.equal(cell["x:f"]._text,v.formula.slice(1),ref);
      assert.equal(cell["x:v"]._text,String(v.value),ref);
    }
    assert.equal(page.getRange(addr).values[0][0] ?? null, v?.value ?? v, ref);
  }
  if (media[index].size) {
    const drawing = index===0 ? "drawing1.xml" : "drawing2.xml";
    const rels = many((await unpack("xl/drawings/_rels/"+drawing+".rels")).Relationships.Relationship);
    const targets = new Map(rels.map(({_attributes:r})=>[r.Id,path.posix.resolve("/xl/drawings",r.Target).slice(1)]));
    const anchors = many((await unpack("xl/drawings/"+drawing))["xdr:wsDr"]["xdr:twoCellAnchor"]);
    const pics = new Map();
    for (const a of anchors) {
      const row=1+Number(a["xdr:from"]["xdr:row"]._text);
      const id=a["xdr:pic"]["xdr:blipFill"]["a:blip"]._attributes["r:embed"];
      pics.set(row,digest(await zip.file(targets.get(id)).async("nodebuffer")));
    }
    assert.deepEqual(pics,media[index],name);
  }
}
const check = await file.inspect({kind:"table",range:"数据统计!B5:L12",include:"values,formulas",tableMaxRows:8,tableMaxCols:11,maxChars:1200});
console.log(check.ndjson);
const errors = await file.inspect({kind:"match",searchTerm:"#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A|#NUM!|#NULL!|#SPILL!|#CALC!",options:{useRegex:true,maxResults:10}});
console.log(errors.ndjson);
file.worksheets.getItem(names[2]).getRange("J6").values=[["test-change"]];
file.recalculate();
assert.equal(file.worksheets.getItem(names[0]).getRange("I6").values[0][0],records[0].parts.length-1);
assert.equal(digest(await fs.readFile(source)),digest(catalogText),"导出期间数据已更改，请重新运行。");
await fs.mkdir(path.dirname(out),{recursive:true});
await fs.copyFile(staged,out);
console.log({out,artifacts:records.length,parts:parts.length,images:photos.length,sources:sources.length,
  thumbnails:media.reduce((n,m)=>n+m.size,0),passages:passages.length});
