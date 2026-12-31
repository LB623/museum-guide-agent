import type {Card} from './store'
import {stopFor,titleOf,type Plan} from './visit'
import dynastyFamilies from '../../data/dynasties.json'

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
  const values:number[]=[],past:number[]=[]
  let lastHourEnd=-1,end=0,hasCurrent=false
  let slot=values
  for(const match of q.matchAll(pattern)){
    const [,sign,number,before,unit,after]=match
    const hours=/^(小|钟|h)/i.test(unit)
    const minutes=(amount(number)+(before||after?0.5:0))*(hours?60:1)
    if(sign)return {minutes:-minutes}
    const beforeTime=q.slice(end,match.index)
    if(!hours&&lastHourEnd>=0&&/^\s*(?:又|零|and)?\s*$/.test(beforeTime)){
      slot[slot.length-1]+=minutes
    }else{
      const historical=/原来|原本|本来|之前|起初/.test(beforeTime)
      const current=/现在|目前|还剩|只剩|剩下|剩余|改为|改成/.test(beforeTime)
      if(current&&!hasCurrent&&!/还是|或/.test(beforeTime))past.push(...values.splice(0))
      if(current)hasCurrent=true
      slot=historical&&!current?past:values
      slot.push(minutes)
    }
    end=match.index+match[0].length
    lastHourEnd=hours?match.index+match[0].length:-1
  }
  const unique=[...new Set(values.length?values:past)]
  if(unique.length>1)return {conflict:unique.map(n=>n+'分钟').join('、')}
  return {minutes:unique[0]}
}

const families:Record<string,string[]>=dynastyFamilies
const dynasties=Object.keys(families)
const synonyms:Record<string,string>={青铜:'青铜器',铜器:'青铜器',陶瓷:'陶器',新石器:'新石器时代',金质:'黄金'}
const excluded=/不(?:太|怎么|再)?(?:想|要|看|喜欢|考虑|需要|含|包括|安排)|别(?:再)?(?:给我)?(?:看|推荐|安排|去)|排除|跳过|避开|除去|除了|除开|^除|非$/
const included=/想看|只看|要看|推荐|喜欢|改看|看|以外|之外/
const reset=/不限|随便|全部|都可以/
const conjunction=/^(?:和|跟|及|与|以及|还有|、|或者|或)$/
const omitAfter=/^(?:都|也)?(?:(?:别|不要|不想|不)(?:再)?(?:看|推荐|安排|去)|不要|不喜欢|除外|排除)了?[吧啦呀啊哦]?$/
const firstBefore=/(?:(?:^|[^优])先看|(?:第一站|首站|下一站)(?:想要?|希望|准备|计划|打算|要)?(?:是|选|去)?看?)$/
const notFirst=/(?:(?:别|不要|不想|不)再?先|(?:第一站|首站|下一站)(?:别|不要|不想|不)再?)看$/
const seenBefore=/[看去][过完了]了?的?$/
const seenAfter=/^(?:都|也|刚|之前|以前|先前|早先|上次|早|就|已经|已)*[看去][过完了]/
const unseen=/(?:没|未)有?[看去][过完]?/

// Only simplify the gaps between recognized labels. Never rewrite a name or a material.
function actionWords(text:string){
  return text.replace(/(?:[这那此该](?:一|两|[二三四五六七八九十几\d])?|[一两二三四五六七八九十几\d])(?:件|尊|个|组|只|座|对|把|枚|套|幅|位)(?:藏品|展品|文物)?/g,'')
    // Remove the whole request phrase so “别再带我去看” retains its negation.
    .replace(/(?:带领|带着?|领着?|帮|给|替|为)?(?:我们?|咱们)|请|一下|仔细|详细|好好/g,'')
    .replace(/刚(?:才|刚)/g,'刚')
    // “不了解” describes familiarity. Only “不想了解” expresses a preference here.
    .replace(/不(?:太|怎么)?了解|去?(?:看(?:一?看)?|参观|了解)/g,verb=>verb.startsWith('不')?verb:'看')
}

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
  if(tag==='青铜')return card.material.split('、').includes(tag)
  return [card.category,...card.tags,card.name,...card.aliases].includes(tag)
}
export function matches(card:Card,theme:string[],anyOf:string[]){
  return (!anyOf.length||anyOf.some(tag=>matchesTerm(card,tag)))&&theme.every(part=>{
    const tag=part.replace(/^!/,'')
    const hit=matchesTerm(card,tag)
    return part.startsWith('!')?!hit:hit
  })
}

export function planIntent(text:string,cards:Card[],themes:string[]){
  const time=duration(text)
  const q=text.replace(/\s/g,'')
  const topics=new Map<string,string>()
  const categories=[...new Set([...cards.map(c=>c.category),'瓷器','金银器','兵器','书画','壁画','漆器'])]
  for(const tag of [...themes,...dynasties,...categories])topics.set(tag,tag)
  for(const era of dynasties){
    topics.set(era+'代',era)
    topics.set(era+'朝',era)
  }
  for(const [alias,tag] of Object.entries(synonyms))topics.set(alias,tag)
  const names=new Map<string,string>()
  for(const c of cards)for(const name of [c.name,...c.aliases])if(name)names.set(name,c.id)
  // Prefer a complete name (唐三彩骆驼) over a shorter label within that name (唐).
  const words=[...new Set([...names.keys(),...topics.keys()])].sort((a,b)=>b.length-a.length)
  const terms=new Set<string>(),preferred=new Set<string>(),either=new Set<string>()
  const reported=new Set<string>(),correctedVisits=new Set<string>()
  const avoidFirst=new Set<string>()
  let first:string|undefined
  for(const clause of q.split(/[，,。；;？！?!]/)){
    const mentions:{start:number,end:number,word:string,id?:string}[]=[]
    for(let i=0;i<clause.length;i++){
      const word=words.find(k=>clause.startsWith(k,i))
      if(!word)continue
      const end=i+word.length,suffix=clause.slice(end)
      if(word.length===1&&dynasties.includes(word)&&suffix&&!/^(?:的|和|与|、|时期|朝|代|青铜|铜器|陶瓷)/.test(suffix)&&
        !categories.some(c=>suffix.startsWith(c)))continue
      mentions.push({start:i,end,word,id:names.get(word)})
      i=end-1
    }
    // Resolve shared predicates after finding the whole list, including “甲和乙都别再看了”.
    const gap=(i:number)=>actionWords(clause.slice(mentions[i-1]?.end||0,mentions[i]?.start))
    const subject=(i:number)=>mentions[i]&&(mentions[i].id||categories.includes(mentions[i].word))
    let negative=false,soft=false
    for(let i=0;i<mentions.length;){
      const start=i++
      while(i<mentions.length&&conjunction.test(gap(i)))i++
      const group=mentions.slice(start,i)
      const prefix=gap(start),suffix=gap(i)
      const firstCue=firstBefore.test(prefix)||/^(?:想|希望)?(?:先看|(?:优先)?作为首站|开始)/.test(suffix)
      if(excluded.test(prefix))negative=true
      else if(included.test(prefix)||firstCue)negative=false
      if(/只(?:想)?看|只要/.test(prefix))soft=false
      else if(/优先|喜欢|偏好|感兴趣/.test(prefix))soft=true
      const omit=negative||omitAfter.test(suffix)
      const correction=unseen.test(prefix)||unseen.test(suffix)
      const visited=!correction&&(seenBefore.test(prefix)||seenAfter.test(suffix))
      const alternatives=group.length>1&&(group.every(m=>m.id)||group.slice(1).some((_,j)=>gap(start+j+1).startsWith('或')))
      for(const {id,word} of group){
        // In a single noun phrase such as 青铜兵器, the adjacent subject supplies the category.
        const material=word==='青铜'&&group.length===1&&(
          (subject(i)&&/^的?$/.test(suffix))||(subject(start-1)&&/^的?$/.test(prefix)))
        const tag=id||material?word:topics.get(word)!
        if(id&&(notFirst.test(prefix)||notFirst.test(suffix))){
          if(first===id)first=undefined
          avoidFirst.add(id)
        }else if(omit){
          if(first===id)first=undefined
          terms.add('!'+tag)
        }else if(id&&firstCue&&group.length===1){
          first=id
          avoidFirst.delete(id)
          reported.delete(id)
          for(const term of terms)if(term.startsWith('!')&&names.get(term.slice(1))===id)terms.delete(term)
        }else if(id&&correction){
          reported.delete(id)
          correctedVisits.add(id)
        }else if(id&&visited){
          if(first===id)first=undefined
          correctedVisits.delete(id)
          reported.add(id)
        }else if(soft)preferred.add(tag)
        else if(alternatives)either.add(tag)
        else terms.add(tag)
      }
    }
  }
  const theme=terms.size||preferred.size||either.size||reset.test(q)?[...terms]:undefined
  const simple=/别讲得?太专业|不要太专业|通俗(?:一点|些)?|简单点讲/.test(q)
  const needsModel=!!q&&theme===undefined&&!first&&!avoidFirst.size&&!reported.size&&!correctedVisits.size&&!time.conflict&&
    (time.minutes===undefined||/看|想听|了解|欣赏|感兴趣|关于|喜欢|推荐|换成|主题/.test(q))
  return {...time,theme,first,avoidFirst,needsModel,simple,preferred:[...preferred],anyOf:[...either],reported:[...reported],correctedVisits}
}

// Work on a copy. Nothing in the active plan changes before the visitor confirms.
export function proposePlan(draft:Omit<Plan,'stops'>,cards:Card[],choices:Card[],old:Plan,done:string[],first:string,retained?:Card,avoidFirst?:Set<string>){
  const {budget,theme,preferred,anyOf}=draft
  const label=[theme.length?themeLabel(theme):'',anyOf.join('或')].filter(Boolean).join('、')||'全部馆藏'
  if(retained&&!matches(retained,theme,anyOf))
    return {error:'正在看的“'+titleOf(retained)+'”不符合“'+label+'”，请修改主题或取消保留这一站。'}
  if(theme.length+Number(!!anyOf.length)>1&&!cards.some(a=>matches(a,theme,anyOf)))
    return {error:'这些条件无法同时满足（'+label+'），请修改主题或放宽筛选。'}
  if((theme.length||anyOf.length)&&!choices.length)
    return {error:'当前馆藏没有符合“'+label+'”的未看文物，请放宽筛选。'}
  if(first&&!choices.some(c=>c.id===first)){
    const card=cards.find(c=>c.id===first)
    return {error:'首站“'+(card?titleOf(card):'所选文物')+'”已看过、已跳过或不符合主题“'+label+'”，请换一件或改为自动选择。'}
  }
  const pool=choices.slice()
  if(!pool.length)return {error:'可选文物都已看过或跳过了。可以查看本次参观，或开始新参观。'}
  const n=Math.min(pool.length,Math.ceil(budget/4))
  const explicit=[first,retained?.id]
  let notice=''
  if(n===1&&retained&&first&&first!==retained.id){
    explicit.unshift(retained.id)
    notice='本次只安排一站，优先保留“'+titleOf(retained)+'”。如需更换首站，请取消保留。'
  }
  const order=old.stops.map(p=>p.id)
  const rank=(a:Card,ids:(string|undefined)[])=>ids.includes(a.id)?ids.indexOf(a.id):ids.length
  const preference=(a:Card)=>preferred.filter(tag=>matchesTerm(a,tag)).length
  pool.sort((a,b)=>rank(a,explicit)-rank(b,explicit)||preference(b)-preference(a)||rank(a,order)-rank(b,order))
  if(!first&&avoidFirst?.has(pool[0].id)){
    const next=pool.findIndex(c=>!avoidFirst.has(c.id))
    if(next<0||retained&&n===1)return {error:'没有符合要求的首站，请指定其他首站或调整条件。'}
    pool.unshift(...pool.splice(next,1))
  }
  const stops=pool.slice(0,n).map((a,i)=>stopFor(a,Math.floor(budget/n)+(i>=n-budget%n?1:0)))
  return {plan:{...draft,stops:[...old.stops.filter(p=>done.includes(p.id)),...stops]},notice}
}
