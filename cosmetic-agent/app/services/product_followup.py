"""Conservative catalogue identity, explicit constraints and follow-up rendering."""
import re


def normalized(value):
    return re.sub(r'[^0-9a-z\u4e00-\u9fff]+', '', str(value or '').casefold())


def catalogue_identity(product):
    # Retain size, formulation and variant: dedupe identical products, not a whole series.
    name = normalized(product.get('name_zh') or product.get('name'))
    brand = normalized(product.get('brand'))
    aliases = {'肌研': ('hadalabo', '肌研'), 'hadalabo': ('hadalabo', '肌研'),
               '曼秀雷敦': ('mentholatum', '曼秀雷敦'), 'mentholatum': ('mentholatum', '曼秀雷敦')}
    brand_aliases = aliases.get(brand, (brand,))
    for _ in range(3):
        for alias in sorted(brand_aliases, key=len, reverse=True):
            if alias and name.startswith(alias):
                name = name[len(alias):]
                break
        else:
            break
    brand = {'hadalabo': '肌研', 'mentholatum': '曼秀雷敦'}.get(brand, brand)
    return (brand, name) if name else ('id', str(product.get('id') or ''))


def fragrance_requirement(message, previous=False):
    if re.search(r'(不用|不必|不需要|取消)(?:要求|限制)?無香精|香精(?:可以|沒關係|不介意)', message):
        return False
    if re.search(r'無香精|不含香精|不要香精|避免香精|fragrance[ -]?free', message, re.I):
        return True
    return previous


def verified_fragrance_free(product):
    """Missing fragrance in a partial ingredient list is not proof of absence."""
    sources = product.get('source_urls') or ([product['source_url']] if product.get('source_url') else [])
    sourced = any(str(url).startswith(('https://', 'http://')) for url in sources)
    claim = str(product.get('name') or '') + ' ' + str(product.get('description') or '')
    explicit = bool(re.search(r'無香精|不含香精|未添加香精|fragrance[ -]?free', claim, re.I))
    negative = bool(re.search(r'不是無香精|非無香精|未(?:宣稱|標示|確認).*無香精|not\s+fragrance[ -]?free', claim, re.I))
    return sourced and explicit and not negative


def comparison_reply(message, products):
    """Compare the displayed set; never silently replace it with a new search."""
    if not products or not re.search(r'比較|哪(?:個|款)|差(?:別|異)', message):
        return None
    if re.search(r'換一批|找其他|重新找|不要這些|無香精|不含香精|預算', message):
        return None
    if not re.search(r'這些|這幾|上面|剛剛|剛才|前面|哪(?:個|款)|比較', message):
        return None
    seen = set(); rows = []
    for product in products:
        key = catalogue_identity(product)
        if key in seen:
            continue
        seen.add(key)
        ingredients = [str(x) for x in product.get('ingredients', []) if str(x).strip()]
        if re.search(r'保濕|補水', message):
            ingredients = [x for x in ingredients if re.search(r'甘油|玻尿酸|神經醯胺|角鯊|泛醇|B5|glycer|hyaluron|ceramide|squalane|panthenol', x, re.I)]
        detail = '已列出的相關成分：' + '、'.join(ingredients[:5]) if ingredients else '目前顯示的成分資料不足，無法據此判定。'
        price = product.get('price')
        price_text = f'；參考價格 NT${price:g}' if isinstance(price, (int, float)) and price > 0 else ''
        rows.append(f"- {product.get('name', '未命名商品')}：{detail}{price_text}")
    return '先比較剛才那組商品，不更換清單：\n\n' + '\n'.join(rows) + '\n\n這些資料只能比較已知成分與價格；缺少濃度、完整配方及同條件測試，不能直接判定哪款保濕效果最好。'
