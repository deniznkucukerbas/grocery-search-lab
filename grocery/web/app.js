const byId = id => document.getElementById(id)
const input = byId('query')
const products = byId('products')
const bag = byId('bag')
const prices = new Intl.NumberFormat('en-US', {style:'currency',currency:'USD'})
const icon = name => `<svg class="icon" aria-hidden="true"><use href="#icon-${name}"/></svg>`
const picks = [
  ['Browse',''],['Oat milk','carton-blue'],['Pizza','pizza-red'],['Coffee','bag-pink'],
  ['Avocado','avocado'],['Pasta','pasta-green'],['Ice cream','tub-mint'],
  ['Apples','apple-red'],['Bread','bread'],['Juice','bottle-orange']
]
byId('popular').innerHTML = picks.map(([name,art]) => {
  const q = art ? name.toLowerCase() : ''
  const image = art ? productArt({art, name:name==='Oat milk'?'Oat Milk':name, brand:''}) : ''
  return `<button data-query="${q}">${image}${name}</button>`
}).join('')

let currentQuery
let depth
let activeRequest
let items = []
const cart = new Map()
function cartSize() {
  byId('count').textContent = [...cart.values()].reduce((n,row) => n+row.count,0)
}
function quantity(item) {
  const count = cart.get(item.id)?.count || 0
  const id = escaped(item.id), name = escaped(item.name)
  return `<div class="qty" data-id="${id}">
    ${count ? `<button aria-label="Remove one ${name}" data-step="-1">${icon('minus')}</button><span>${count}</span>` : ''}
    <button aria-label="Add ${name} to bag" data-step="1">${icon('plus')}</button>
  </div>`
}

function showBag() {
  let cents = 0
  const rows = [...cart.values()].map(({item,count}) => {
    const lineTotal = Math.round(item.price * 100) * count
    cents += lineTotal
    return `<div class="bag-item">
      ${productArt(item)}
      <div><h3>${escaped(item.name)}</h3><p>${escaped(item.store)}</p><p>${prices.format(lineTotal / 100)}</p></div>
      ${quantity(item)}
    </div>`
  })
  byId('bag-items').innerHTML = rows.join('') || `<div class="empty">${icon('bag')}<h3>Your bag is empty</h3>
    <p>Use the plus button on any item to add it here.</p></div>`
  byId('total').textContent = prices.format(cents/100)
}
function changeQuantity(button) {
  const id = button.closest('[data-id]').dataset.id
  const row = cart.get(id) || {item:items.find(i => i.id===id), count:0}
  row.count += Number(button.dataset.step)
  if (row.count) cart.set(id,row)
  else cart.delete(id)
  cartSize()
  if (bag.open) showBag()
  const onShelf = [...products.querySelectorAll('.qty')].find(node => node.dataset.id===id)
  if (onShelf) onShelf.outerHTML = quantity(row.item)

  // Restore keyboard focus after replacing the stepper.
  const scope = bag.open ? bag : products
  const widget = [...scope.querySelectorAll('.qty')].find(node => node.dataset.id===id)
  const next = widget?.querySelector(`[data-step="${button.dataset.step}"]`) || widget?.querySelector('button')
  const focusTarget = next || byId('back')
  focusTarget.focus({preventScroll:true})
}

function showProducts(data) {
  items = data.items
  const shown = data.total > items.length ? `${items.length} of ${data.total}` : data.total
  const ms = Number(data.latency_ms).toLocaleString('en-US',{maximumFractionDigits:1})
  byId('status').textContent = `${shown} ${data.total === 1 ? 'item' : 'items'} · ${data.depth}-offer limit · ${ms} ms`
  if (!items.length) {
    const current = depth === 20
    products.innerHTML = `<div class="empty">
      ${icon('search')}
      <h3>No available items found</h3>
      <p>${current ? 'Try checking more nearby store offers for the same search.' :
        'Try a shorter search or browse the available groceries.'}</p>
      ${current ? `<button class="solid" data-depth="60">Try PR #142 ${icon('arrow')}</button>` :
        '<button class="solid" data-query="">Browse groceries</button>'}
    </div>`
    return
  }
  products.innerHTML = items.map(item => `
    <article class="card">
      <div class="thumb">${productArt(item)}${quantity(item)}</div>
      <div class="price">${prices.format(item.price)}</div>
      <h3>${escaped(item.name)}</h3>
      <p>${escaped(item.brand)}</p>
      <p class="store">${icon('store')}${escaped(item.store)}</p>
    </article>`).join('')
}

async function search(q, version, push = true) {
  currentQuery = q.trim()
  depth = version === 20 ? 20 : 60
  activeRequest?.abort()
  activeRequest = new AbortController()
  const {signal} = activeRequest
  const params = new URLSearchParams({q:currentQuery,depth})
  if (push && location.search !== '?' + params) history.pushState(null,'','?' + params)
  input.value = currentQuery
  byId('clear').hidden = !currentQuery
  byId('title').textContent = currentQuery ? currentQuery[0].toUpperCase() + currentQuery.slice(1) : 'Market picks'
  for (const node of document.querySelectorAll('.switch button')) {
    node.setAttribute('aria-pressed',Number(node.dataset.depth)===depth)
  }
  for (const node of byId('popular').children) {
    node.setAttribute('aria-pressed',node.dataset.query===currentQuery.toLowerCase())
  }
  byId('status').textContent = 'Checking nearby stores…'
  products.replaceChildren()
  try {
    const res = await fetch('/api/search?' + params,{signal,cache:'no-store'})
    if (!res.ok) throw new Error('Search could not load')
    const data = await res.json()
    if (!signal.aborted) showProducts(data)
  } catch (error) {
    if (signal.aborted) return
    byId('status').textContent = 'Search unavailable'
    products.innerHTML = `<div class="empty"><h3>Couldn’t load groceries</h3>
      <p>Please try the search again.</p><button class="solid" data-depth="${depth}">Try again</button></div>`
  }
}

byId('search').onsubmit = event => {
  event.preventDefault()
  search(input.value,depth)
  input.blur()
}
byId('clear').onclick = () => {
  search('',depth)
  input.focus()
}
input.oninput = () => {byId('clear').hidden = !input.value}
byId('home').onclick = event => {
  if (event.metaKey || event.ctrlKey || event.shiftKey) return
  event.preventDefault()
  search('',depth)
}
document.addEventListener('click',event => {
  const button = event.target.closest('button')
  if (!button) return
  if (button.hasAttribute('data-step')) changeQuantity(button)
  if (button.hasAttribute('data-depth')) search(input.value, Number(button.dataset.depth))
  if (button.hasAttribute('data-query')) search(button.dataset.query,depth)
})
byId('open-bag').onclick = () => {
  showBag()
  bag.showModal()
}
byId('close-bag').onclick = byId('back').onclick = () => bag.close()
bag.onclick = event => {if (event.target === bag) bag.close()}

function fromLocation() {
  const params = new URLSearchParams(location.search)
  search(params.get('q') ?? 'oat milk',Number(params.get('depth')),false)
}
window.addEventListener('popstate',fromLocation)
fromLocation()
