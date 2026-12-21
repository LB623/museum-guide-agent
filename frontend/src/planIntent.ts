import type {Card} from './store'

const digits='零一二三四五六七八九'
const units:Record<string,number>={十:10,百:100,千:1000,万:10000}
function amount(value:string){
  if(value==='半')return 0.5
  if(!Number.isNaN(Number(value)))return Number(value)
  let total=0,part=0
  for(const ch of value.replaceAll('两','二').replaceAll('〇','零')){
    if(ch in units){
      total+=(part||1)*units[ch]
      part=0
    }else part=part*10+digits.indexOf(ch)
  }
  return total+part
}

const small='zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen'.split(' ')
const tens='twenty thirty forty fifty sixty seventy eighty ninety'.split(' ')
function normalizeTime(text:string){
  return text.normalize('NFKC').toLowerCase()
    .replace(/\b(one|an?) and a half\b/g,'1.5')
    .replace(/\bhalf (?:an? )?hour\b/g,'30分钟')
    .replace(/\ban? hour\b/g,'1小时')
    .replace(/\b(twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)(?:[ -](one|two|three|four|five|six|seven|eight|nine))?\b/g,
      (_,ten,one)=>String((tens.indexOf(ten)+2)*10+(one?small.indexOf(one):0)))
    .replace(/\b[a-z]+\b/g,word=>small.includes(word)?String(small.indexOf(word)):word)
}

// Adjacent hour and minute parts are one duration. Compare alternatives by value.
export function duration(text:string){
  const q=normalizeTime(text)
  const pattern=/([负−-]?)\s*(\d+(?:\.\d+)?|[〇零一二三四五六七八九十百千万两]+|半)\s*(?:个\s*)?(半?)\s*(小时|钟头|分[钟鍾]?|hours?|hrs?|h|minutes?|mins?|m)\s*(半?)/gi
  const values:number[]=[]
  let lastHourEnd=-1
  for(const match of q.matchAll(pattern)){
    const [,sign,number,before,unit,after]=match
    const hours=/^(小|钟|h)/i.test(unit)
    const minutes=(amount(number)+(before||after?0.5:0))*(hours?60:1)
    if(sign)return {minutes:-minutes}
    if(!hours&&lastHourEnd>=0&&/^\s*(?:又|零|and)?\s*$/.test(q.slice(lastHourEnd,match.index))){
      values[values.length-1]+=minutes
    }else values.push(minutes)
    lastHourEnd=hours?match.index+match[0].length:-1
  }
  const unique=[...new Set(values)]
  if(unique.length>1)return {conflict:unique.map(n=>n+'分钟').join('、')}
  return {minutes:unique[0]}
}

const dynasties='旧石器时代 新石器时代 夏 商 商周 西周 东周 周 春秋 战国 秦 西汉 东汉 汉 三国 晋 西晋 东晋 南北朝 北朝 北魏 隋 唐 五代 辽 北宋 南宋 宋 金 元 明 清 近现代'.split(' ')
const zhou=['西周','东周','春秋','战国']
const families:Record<string,string[]>={汉:['西汉','东汉'],周:zhou,商周:['商',...zhou],宋:['北宋','南宋']}
const synonyms:Record<string,string>={青铜:'青铜器',铜器:'青铜器',陶瓷:'陶器',新石器:'新石器时代',金质:'黄金'}
const excluded=/不(?:太|怎么|再)?(?:想|要|看|喜欢|考虑|需要|含|包括|安排)|别(?:给我)?(?:看|推荐|安排)|排除|跳过|避开|除去|除了|除开|^除|非$/
const included=/想看|只看|要看|推荐|喜欢|改看|看|以外|之外/
const reset=/不限|随便|全部|都可以/

// A catalog label may itself contain 、. Only join conditions for display.
export function themeLabel(theme:string[]){
  if(!theme.length)return '全部馆藏'
  return theme.map(part=>{
    const name=part.replace(/^!/,'')
    return (part.startsWith('!')?'排除':'')+name+(name.length===1&&dynasties.includes(name)?'代':'')
  }).join('、')
}
function matchesTerm(card:Card,tag:string){
  // 金 is both a dynasty and a material in the catalog.
  if(dynasties.includes(tag))return card.dynasty===tag||families[tag]?.includes(card.dynasty)
  if(tag==='黄金')return card.material.split('、').includes('金')
  return [card.category,...card.tags,card.name,...card.aliases].includes(tag)
}
export function matches(card:Card,theme:string[]){
  return theme.every(part=>{
    const tag=part.replace(/^!/,'')
    const hit=matchesTerm(card,tag)
    return part.startsWith('!')?!hit:hit
  })
}

export function planIntent(text:string,cards:Card[],themes:string[]){
  const time=duration(text)
  const q=text.replace(/\s/g,'')
  const topics=new Map<string,string>()
  for(const tag of [...themes,...dynasties,'瓷器','金银器','兵器','书画','壁画','漆器'])topics.set(tag,tag)
  for(const era of dynasties){
    topics.set(era+'代',era)
    topics.set(era+'朝',era)
  }
  for(const [alias,tag] of Object.entries(synonyms))topics.set(alias,tag)
  const names=new Map<string,string>()
  for(const c of cards)for(const name of [c.name,...c.aliases])if(name)names.set(name,c.id)
  // Prefer a complete name (唐三彩骆驼) over a shorter label within that name (唐).
  const words=[...new Set([...names.keys(),...topics.keys()])].sort((a,b)=>b.length-a.length)
  const terms=new Set<string>(),named=new Set<string>()
  for(const clause of q.split(/[，,。；;？！?!]/)){
    let previous=0,negative=false
    for(let i=0;i<clause.length;i++){
      const word=words.find(k=>clause.startsWith(k,i))
      if(!word)continue
      const prefix=clause.slice(previous,i),suffix=clause.slice(i+word.length)
      if(word.length===1&&dynasties.includes(word)&&suffix&&!/^(?:的|和|与|、|时期|朝|代|青铜|陶器|玉器)/.test(suffix))continue
      if(excluded.test(prefix))negative=true
      else if(included.test(prefix))negative=false
      const omit=negative||/^(?:都)?(?:不要|不看|不想看|不喜欢|除外|排除)(?:了|吧)?$/.test(suffix)
      const id=names.get(word)
      if(id&&!omit)named.add(id)
      if(!id||omit||/只(?:想)?看/.test(prefix))terms.add((omit?'!':'')+(id?word:topics.get(word)!))
      previous=i+word.length
      i=previous-1
    }
  }
  const theme=terms.size?[...terms]:reset.test(q)?[]:undefined
  const first=named.size===1?[...named][0]:undefined
  const needsModel=!!q&&theme===undefined&&!first&&!time.conflict&&
    (time.minutes===undefined||/看|想听|了解|欣赏|感兴趣|关于|喜欢|推荐|换成|主题/.test(q))
  return {...time,theme,first,needsModel}
}
