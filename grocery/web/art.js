// Original package artwork. A 180 px square can be used on the shelf or in the bag.
const MARKET_COLORS = {
  blue:   ['#8BC8FB','#122f69','#fff6d5'],
  mint:   ['#a7e4cb','#174e42','#fff4be'],
  cream:  ['#fff0c1','#af4222','#fd8e60'],
  pink:   ['#ffb5bf','#921f38','#fff6da'],
  violet: ['#c6b9ff','#382771','#ffe481'],
  cocoa:  ['#8a4d3d','#fff0c7','#efac8b'],
  green:  ['#24764f','#fff7be','#bdda80'],
  red:    ['#ed5641','#fff9dd','#ffbe57'],
  yellow: ['#ffd34e','#5c330d','#fff8d8'],
  orange: ['#ffa74e','#80340f','#fff2bd'],
  sky:    ['#2575ac','#fdf4dc','#83c6e3']
}

function escaped(value) {
  return String(value).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;')
}

function productArt(item) {
  const [shape, shade] = item.art.split('-')
  const [color, ink, accent] = MARKET_COLORS[shade] || MARKET_COLORS.cream
  const name = item.name
  const brand = item.brand.toUpperCase()
  const rect = (x,y,w,h,fill,r=0) => `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${r}" fill="${fill}"/>`
  const circle = (x,y,r,fill) => `<circle cx="${x}" cy="${y}" r="${r}" fill="${fill}"/>`
  const label = (txt,x,y,size,fill=ink,family='Arial',tracking=0) =>
    `<text x="${x}" y="${y}" font-family="${family}, sans-serif" fill="${fill}" font-size="${size}" font-weight="900" letter-spacing="${tracking}" text-anchor="middle">${escaped(txt)}</text>`
  const bunch = (n, draw) => Array.from({length:n}, (_,i) => draw(i)).join('')
  const ray = (x,y,n,draw) => bunch(n, i => `<g transform="rotate(${i*360/n} ${x} ${y})">${draw}</g>`)
  const brandLine = (x,y,width=66) => label(brand,x,y,Math.min(8, width/brand.length/0.82),ink,'Arial',0.65)
  const title = /oat milk/i.test(name) ? 'Oat' :
    ['Milk','Chips','Coffee','Oats','Cereal','Rice','Beans','Juice','Cola','Popcorn','Butter','Cheese','Yogurt','Pesto','Tea','Sauce','Jam','Almonds','Granola','Soup','Dough','Cookies','Water','Ice Cream','Soda','Oil','Bars','Kombucha','Chickpeas'].find(word=>name.includes(word)) || name.split(' ').at(-1)
  const tag = name.replace(title === 'Oat' ? 'Oat Milk' : title,'').trim().toUpperCase()
  const kind = (x,y,width=62) => label(tag,x,y,Math.min(7.8,width/Math.max(tag.length,1)/0.77),ink,'Arial',0.3)
  const headline = (text,x,y,w) => label(text,x,y,Math.min(24,w/(text.length*0.55)),ink,'Georgia',-0.8)
  const seal = (x,y,r) => `<g transform="translate(${x} ${y}) scale(${r/12})">
    ${ray(0,0,10,rect(-3,-13,6,12,accent,3))}${circle(0,0,6,ink)}
    </g>`
  const foil = (y,x=42,w=96) => rect(x,y,w,7,'#1c0c001b') +
    bunch(Math.floor(w/3),i=>rect(x+3*i,y,1,7,'#ffffff66'))

  function carton() {
    const fonts = {blue:'Arial Black,Arial',cream:'Georgia',mint:'Georgia',pink:'Georgia',violet:'Arial Black,Arial',cocoa:'Georgia'}
    const accentType = {blue:0,cream:1,mint:2,pink:3,violet:4,cocoa:5}[shade] ?? 1
    const graphics = [
      `<path fill="${accent}" d="M54 144q21-8 26-12 18-17 42-7v32H54Z"/><path fill="${ink}" d="M54 147q13 5 32-4t36-8v22H54Z"/>`,
      `<path d="M62 151a26 26 0 1 1 52 0" fill="${accent}"/><path d="M54 133q28 21 68 0v24H54Z" fill="${ink}"/>`,
      `<path d="M54 126q34 0 47 13t21-2v20H54Z" fill="${ink}"/><path d="M54 139q35 13 68-20v38H54Z" fill="${accent}"/>`,
      `<path d="M54 138q14-27 25 1 11-23 21-1t22-1v20H54Z" fill="${ink}"/>`,
      `<path d="M54 139q11-12 28-5t40-1v24H54Z" fill="${ink}"/>`,
      `<path d="M54 144q11-25 33-9t35-7v29H54Z" fill="${accent}"/>`
    ]
    const size = title === 'Oat' ? 35 : 28
    return `<g transform="rotate(${[ -3,2,-1,2,-2,1 ][accentType]} 90 90)">
      <path d="M54 52 44 59V38l1-19h66l11 33Z" fill="${color}"/>
      <path d="M44 59V38l1-13L54 52v105l-10-7Z" fill="${ink}" opacity=".34"/>
      <path d="M44 59V38l1-13L54 52v105l-10-7Z" fill="${color}"/>
      <path d="M44 59V38l1-13L54 52v105l-10-7Z" fill="#271b1738"/>
      ${rect(45,16,66,10,color,1)}${rect(46,17,64,1,'#ffffff9c')}
      <path d="M45 26h66l11 26H54Z" fill="#ffffff35"/>
      <g transform="translate(80 33) rotate(-7)">
        <ellipse cx="0" cy="6" rx="13" ry="5.5" fill="#25170d26"/>
        ${rect(-12,-2,24,9,'#d6dad3',3)}
        ${bunch(9,i=>rect(-10+i*2.4,0,1,6,'#ffffffcf'))}
        <ellipse cx="0" cy="-1" rx="12" ry="4.9" fill="#fffdf5"/>
      </g>
      ${rect(54,52,68,105,color)}
      ${rect(54,52,68,1.9,'#ffffff7a')}
      ${brandLine(88,66,59)}
      <g transform="skewX(${[0,-6,-8,-8,0,-4][accentType]})">
        ${label(title,88+[0,9,11,11,0,6][accentType],96,size,ink,fonts[shade] || 'Arial',-1.9)}
      </g>
      ${title === 'Oat' ? label('M I L K',88,107,8) : ''}
      ${kind(88,118,59)}
      ${graphics[accentType]}
      ${accentType === 0 ? '' : seal(88,132,11)}
      ${label('32 FL OZ',88,153,5,[2,5].includes(accentType)? shade==='cocoa'?'#582a18':ink:color)}
      ${rect(54,53,2,103,'#ffffff4d')}
      ${rect(117,53,5,104,'#69422c0c')}
      ${rect(54,155,68,2,'#20100825')}
    </g>`
  }
  function box() {
    const pizza = shape === 'pizza'
    const x = pizza ? 30:45, w = pizza?124:96
    const side = `<path d="M${x} 29l-9 6v111l9 7Z" fill="${color}"/><path d="M${x} 29l-9 6v111l9 7Z" fill="#3d1c0038"/>`
    let picture = ''
    if (pizza) {
      picture = `<g transform="translate(92 103) scale(.9)">
        ${circle(0,1,40,'#642e1188')}${circle(0,0,40,'#cd682d')}${circle(0,0,37,'#fbb546')}${circle(0,0,32,'#cc3823')}${circle(0,0,30,'#f9d16a')}
        ${ray(0,0,6,circle(0,22,7,name.includes('Cheese')?'#ffeea0':'#d74523')+'<path d="M6 18q15 2 11 9-10-1-11-9" fill="#348543"/>')}
        ${ray(0,0,4,circle(3,8,5,'#fff6b3'))}
      </g>`
    } else if (shape === 'pasta') {
      picture = rect(56,85,74,57,'#f5b72f',8)+bunch(8, i=>rect(59+8.6*i,88,6,51,'#ffe37e',2))
    } else {
      picture = seal(92,114,25)
    }
    return `<g transform="rotate(-4 90 90)">${side}${rect(x,29,w,124,color)}${rect(x,29,w,2,'#ffffff75')}
      ${brandLine(92,43)}${headline(pizza?'PIZZA':shape==='pasta'?'Pasta':title,92,63,w-15)}${picture}
      ${kind(92,pizza?149:76,80)}</g>`
  }
  function bottle() {
    return `<g transform="rotate(3 90 90)">
      <path d="M75 31h30v17q0 4 11 12t10 19v67q0 12-12 12H66q-12 0-12-12V79q0-11 10-19t11-12Z" fill="${color}"/>
      ${rect(73,19,34,16,ink,3)}${rect(75,35,30,4,'#31200924')}
      ${rect(54,76,72,65,'#fff7da')}
      ${label(brand,90,88,Math.min(7,72/brand.length),'#3d392f')}
      ${circle(90,106,14,color)}
      <path d="M89 98q2-12 14-9-4 9-14 9" fill="#2b753e"/>
      ${label(title,90,132,Math.min(15,105/title.length),'#273c2d','Georgia')}
      ${rect(60,69,5,80,'#ffffff3b',2)}${rect(118,68,7,80,'#301b0019',2)}</g>`
  }
  function packet() {
    if(shape==='bag'){
      return `<g transform="rotate(-4 90 90)">
        <path d="M39 23h102q-6 22-3 38t-3 34l6 61H39q5-19 2-43t1-53Z" fill="${color}"/>
        ${foil(23,39,102)}${foil(149,39,102)}
        <path d="m45 31 9 24-8 39 9 35-10 19q1-42 0-117" fill="#fff5d336"/>
        <path d="M135 30q-4 20-6 43t-1 50l9 25" fill="#3317001c"/>
        ${brandLine(90,51,80)}${headline(title,90,79,75)}${kind(90,94,78)}${seal(90,120,18)}
      </g>`
    }
    const jar = shape==='jar', tub=shape==='tub'
    const x=tub?31:jar?44:53, top=tub?60:jar?50:31, w=180-x*2
    return `<g transform="rotate(-4 90 90)">
      ${rect(x,top,w,156-top,color,15)}
      ${rect(x,top-4,w,tub?15:jar?19:9,jar?ink:tub?accent:'#c9ccc6',4)}
      ${rect(x+3,top-3,w-6,2,'#ffffff8f')}
      ${rect(x,top+16,w,124-top,'#fffbee32')}
      ${brandLine(90,top+30,w-12)}${headline(title,90,top+53,w-10)}
      ${kind(90,top+66,w-10)}${seal(90,108+top/2,tub?8:14)}
      ${rect(x+6,top+13,5,130-top,'#ffffff42',2)}${rect(166-x,top+16,10,130-top,'#42250817',3)}
    </g>`
  }
  function produce() {
    if (shape.startsWith('avocado')) {
      return `<g transform="translate(-13 0) rotate(-18 90 90)">
       <path d="M59 56c4-41 49-41 54 0 3 21 44 64 9 87-29 20-72 7-75-24-2-18 11-43 12-63Z" fill="#285233"/>
       <path d="M78 35q-14 2-12 36l-9 41q13-6 20-38Z" fill="#527039"/>
       </g><g transform="translate(23 11) rotate(24 90 90)">
        <path d="M62 56c4-40 42-40 48 0 3 23 40 59 10 84-29 18-68 6-71-22-2-18 12-40 13-62Z" fill="#365f24" stroke="#25471f" stroke-width="3"/>
        <path d="M66 57c7-36 34-36 40 0 4 24 37 57 9 79-24 16-56 5-60-19-1-18 8-36 11-60Z" fill="#acd254"/>
        <ellipse cx="88" cy="101" rx="27" ry="38" fill="#efed89"/>${circle(88,111,22,'#814921')}${circle(85,107,18,'#ab652d')}${circle(78,102,6,'#cf8b50')}
       </g>`
    }
    if (shape === 'bread') {
      return `<g transform="rotate(-30 90 90)">
      <ellipse cx="90" cy="94" rx="74" ry="43" fill="#ab5825"/><ellipse cx="90" cy="87" rx="72" ry="38" fill="${shade==='rye'?'#a35b32':'#e7a04c'}"/>
      ${bunch(4,i=>`<path transform="translate(${45+i*28} 0)" d="M-5 62q-9 24 21 40-2-22-21-40" fill="#ffdc8b"/>`)}
      </g>`
    }
    if (shape === 'carrot') {
      return ray(90,90,1,bunch(3,i=>`<g transform="rotate(${-25+i*24} 35 150)">
        <path d="M35 150 76 51q35-11 23 17Z" fill="${['#d95e1a','#f79530','#ee731a'][i]}"/>
        <path d="m86 51 8-29 7 16 22-11-23 32" fill="#298647"/></g>`))
    }
    if (shape === 'banana') {
      return bunch(3,i=>`<g transform="rotate(${-25+i*18} 90 40)"><path d="M101 37q31 71-59 93-2 11 10 11 104 2 56-109" fill="${['#e99712','#fcc327','#ffdb40'][i]}" stroke="#d69717" stroke-width="3"/>${rect(99,28,11,12,'#6c6734')}</g>`)
    }
    const fruit = {red:'#d93a28',yellow:'#f5ad39',pink:'#eb5951',green:'#9cc436'}[shade] ||
      {orange:'#ff991c',lemon:'#f8cf32',tomato:'#ee3924'}[shape]
    return `<path d="M92 56Q82 25 100 18" stroke="#72491f" stroke-width="7" fill="none"/>
       <path d="M94 40q18-31 47-14-17 24-47 14" fill="#388240"/>
       <path d="M92 53Q42 28 34 83C26 123 61 159 88 147c35 16 68-27 58-69-6-29-26-41-54-25" fill="${fruit}"/>
       <path d="M48 90q-2-24 20-26" stroke="#ffffff75" stroke-width="8" stroke-linecap="round" fill="none"/>
       <path d="M132 59q32 66-57 91 82 6 69-71" fill="#61281623"/>`
  }
  const render = { carton, box, pizza:box, pasta:box, bottle, can:packet, jar:packet, tub:packet, bag:packet }
  return `<svg class="pack" viewBox="0 0 180 180" aria-hidden="true">
    <ellipse cx="90" cy="156" rx="57" ry="6" fill="#4b361b12"/>
    ${(render[shape] || produce)()}
  </svg>`
}
