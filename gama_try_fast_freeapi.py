"""Extracted from gama_harness (gama_try_fast_freeapi); live harness context resolved at call time."""


def try_fast_freeapi(harness, text):
    h = harness
    _fastpath_off = h._fastpath_off
    _fmt_bs_num = h._fmt_bs_num
    _folda = h._folda
    _re = h._re
    free_api = h.free_api
    json = h.json
    log = h.log
    if _fastpath_off():
        return None
    """FREEAPI_AUTO_V1: automatski prepoznaj i pozovi keyless API (kurs, vrijeme, metali, radio, knjige, vijesti, olx, film)."""
    try:
        t=(text or '').strip()
        tl=_folda(t.lower())
        # 1) KURS / FX
        _fx_db = bool(_re.search(r'(faktur|promet|kupac|zalih|artikl|ra[cč]un|ponud)', tl))
        _fx_amount = bool(_re.search(r'\d', t)) and bool(_re.search(r'\b(EUR|USD|BAM|CHF|GBP|HRK|RSD)\b', t))
        if (any(k in tl for k in ('kurs','tečaj','tecaj','konvertuj','pretvori','exchange')) or _fx_amount) and not _fx_db:
            cur=_re.findall(r'\b([A-Z]{3})\b', t)
            if not cur:
                cur=[c for c in ('EUR','USD','BAM','CHF','GBP','HRK','RSD','CZK','PLN') if c.lower() in tl]
            if len(cur)>=1:
                base=cur[0]; quote=cur[1] if len(cur)>1 else 'BAM'
                amt=1.0
                mm=_re.search(r'(\d+[\.,]?\d*)\s*'+base, t, _re.I)
                if mm:
                    try: amt=float(mm.group(1).replace(',','.'))
                    except Exception: pass
                r=free_api('frankfurter',{'base':base,'quotes':quote})
                d=r.get('data') if r.get('ok') else None
                if isinstance(d,list) and d:
                    rate=d[0].get('rate'); dt=d[0].get('date')
                    if rate:
                        val=float(rate)*amt
                        return {'ok':True,'say':'%.2f %s = %.4f %s (kurs %.4f, %s)' % (amt, base, val, quote, float(rate), dt),
                                'engine':'freeapi','fastpath':'kurs','via':'frankfurter'}
                r2=free_api('erapi',{'base':base})
                d2=(r2.get('data') or {}).get('rates') if r2.get('ok') else None
                if d2 and quote in d2:
                    return {'ok':True,'say':'%.2f %s = %.4f %s' % (amt, base, amt*float(d2[quote]), quote),'engine':'freeapi','via':'erapi'}
        if any(k in tl for k in ('vrijeme','prognoza','temperatura','weather')):
            mm=_re.search(r'(?:u|za|vrijeme)\s+([A-Za-z\u010c\u0106\u0160\u017d\u0110\u010d\u0107\u0161\u017e\u0111\- ]{3,30})$', t, _re.I)
            city=mm.group(1).strip() if mm else ('Example City' if 'sarajev' in tl else None)
            if city:
                g=free_api('nominatim',{'q':city,'n':1})
                arr=g.get('data') if g.get('ok') else None
                if isinstance(arr,list) and arr:
                    lat=arr[0].get('lat'); lon=arr[0].get('lon')
                    w=free_api('open_meteo',{'lat':lat,'lon':lon})
                    cw=(w.get('data') or {}).get('current_weather') if w.get('ok') else None
                    if cw:
                        return {'ok':True,'say':'%s: %s°C, vjetar %s km/h' % (city, cw.get('temperature'), cw.get('windspeed')),'engine':'freeapi','via':'open-meteo'}
        # 3) METALI
        mm=_re.search(r'(bakar|bakra|bakru|zlata|zlato|zlatu|srebra|srebro|srebru|alocalnij|alocalnija|nikl|nikla|kositar|kositra|cink|cinka|copper|gold|silver)', tl)
        if mm and any(k in tl for k in ('cijena','cijen','kosta','kurs','metal','gram','kilogram','kg')):
            ser={'bakar':'copper','bakra':'copper','bakru':'copper','copper':'copper',
                 'zlato':'gold','zlata':'gold','zlatu':'gold','gold':'gold',
                 'srebro':'silver','srebra':'silver','srebru':'silver','silver':'silver',
                 'alocalnij':'alocalnum','alocalnija':'alocalnum','nikl':'nickel','nikla':'nickel',
                 'kositar':'tin','kositra':'tin','cink':'zinc','cinka':'zinc'}.get(mm.group(1),'copper')
            r=free_api('croncopia',{'series':ser})
            if r.get('ok') and r.get('data'):
                _d = r.get('data') if isinstance(r.get('data'), dict) else {}
                _pr = _d.get('price') if isinstance(_d.get('price'), dict) else {}
                _cur = str(_d.get('base') or 'USD')
                _kg = _pr.get('kilogram')
                _oz = _pr.get('troy_ounce')
                _dt = str(_d.get('timestamp') or '')[:10]
                _ns = _d.get('sources')
                _nm = {'copper':'Bakar','gold':'Zlato','silver':'Srebro','alocalnum':'Alocalnij',
                       'nickel':'Nikl','tin':'Kositar','zinc':'Cink'}.get(ser, ser.title())
                if _kg is not None:
                    _say = '%s: %s %s/kg' % (_nm, _fmt_bs_num(_kg, 2), _cur)
                    if _oz is not None:
                        _say += ' (%s %s/oz)' % (_fmt_bs_num(_oz, 2), _cur)
                    if _dt:
                        _say += ' \u2014 datum %s' % _dt
                    _say += ', izvor croncopia.com'
                    if _ns:
                        _say += ' (%s izvora)' % _ns
                    return {'ok':True,'say':_say,'engine':'freeapi','fastpath':'metali','via':'croncopia'}
                return {'ok':True,'say':'%s (%s): %s' % (_nm, _cur, json.dumps(_d, ensure_ascii=False)[:300]),
                        'engine':'freeapi','fastpath':'metali','via':'croncopia'}
        # 4) RADIO
        if 'radio' in tl and any(k in tl for k in ('stanic','pusti','slusaj','list','nadj')):
            q=_re.sub(r'\b(radio|stanice|stanica|pusti|slusaj|slušaj|nadj|nadji|mi)\b', ' ', tl).strip() or 'rock'
            r=free_api('radio_browser',{'q':q,'n':5})
            arr=r.get('data') if r.get('ok') else None
            if isinstance(arr,list) and arr:
                out='\n'.join('- %s — %s' % (s.get('name'), s.get('url_resolved') or s.get('url')) for s in arr[:5])
                return {'ok':True,'say':'Radio "%s":\n%s' % (q,out),'engine':'freeapi','via':'radio-browser'}
        # 5) KNJIGE
        if any(k in tl for k in ('knjig','book')) and any(k in tl for k in ('o ','nadji','trazi','traži','nadj','preporu')):
            q=_re.sub(r'.*\b(?:knjiga|knjige|book)\b\s*:?\s*', '', t, flags=_re.I).strip() or t
            r=free_api('openlibrary',{'q':q,'n':5})
            arr=(r.get('data') or {}).get('docs') if r.get('ok') else None
            if arr:
                out='\n'.join('- %s (%s)' % (d.get('title'), d.get('first_publish_year')) for d in arr[:5])
                return {'ok':True,'say':'Knjige za "%s":\n%s' % (q,out),'engine':'freeapi','via':'openlibrary'}
        # 6) OLX
        if 'olx' in tl:
            q=_re.sub(r'.*olx\s*', '', t, flags=_re.I).strip() or 'graco'
            r=free_api('olx',{'q':q})
            arr=(r.get('data') or {}).get('data') if r.get('ok') else None
            if isinstance(arr,list) and arr:
                out='\n'.join('- %s — %s KM' % (i.get('title'), i.get('price')) for i in arr[:5])
                return {'ok':True,'say':'OLX "%s":\n%s' % (q,out),'engine':'freeapi','via':'olx'}
        # 7) FILM
        if any(k in tl for k in ('film','serija')) and any(k in tl for k in ('nadji','trazi','traži','o ','koji')):
            q=_re.sub(r'.*\b(?:film|serija)\b\s*:?\s*', '', t, flags=_re.I).strip() or t
            r=free_api('tmdb',{'q':q})
            arr=(r.get('data') or {}).get('results') if r.get('ok') else None
            if arr:
                out='\n'.join('- %s (%s)' % (x.get('title'), (x.get('release_date') or '')[:4]) for x in arr[:5])
                return {'ok':True,'say':'Filmovi za "%s":\n%s' % (q,out),'engine':'freeapi','via':'tmdb'}
    except Exception as e:
        log('try_fast_freeapi greska: %s' % str(e)[:120])
    return None


