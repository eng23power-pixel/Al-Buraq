# -*- coding: utf-8 -*-
"""نوع OSM ⇒ اسم عربي (مشترك بين المزامنة والبناء اليدوي)."""
import re
AR={ # نوع OSM ⇒ اسم عربي يظهر تحت الاسم
 'amenity=hospital':'مستشفى','amenity=clinic':'عيادة','amenity=doctors':'عيادة','amenity=dentist':'طبيب أسنان','amenity=pharmacy':'صيدلية','healthcare=':'مركز صحي',
 'amenity=school':'مدرسة','amenity=kindergarten':'روضة','amenity=university':'جامعة','amenity=college':'كلية','amenity=library':'مكتبة',
 'amenity=place_of_worship':'جامع','amenity=restaurant':'مطعم','amenity=fast_food':'مطعم سريع','amenity=cafe':'مقهى','amenity=fuel':'محطة وقود',
 'amenity=bank':'مصرف','amenity=atm':'صراف آلي','amenity=bureau_de_change':'صيرفة','amenity=police':'مركز شرطة','amenity=fire_station':'دفاع مدني',
 'amenity=townhall':'دائرة حكومية','amenity=courthouse':'محكمة','amenity=post_office':'بريد','amenity=parking':'موقف سيارات','amenity=bus_station':'كراج',
 'amenity=marketplace':'سوق','amenity=car_wash':'غسل سيارات','amenity=car_rental':'تأجير سيارات','amenity=community_centre':'مركز','amenity=social_facility':'دار رعاية',
 'amenity=cinema':'سينما','amenity=theatre':'مسرح','amenity=events_venue':'قاعة','amenity=charging_station':'شحن سيارات','amenity=grave_yard':'مقبرة','amenity=veterinary':'بيطري',
 'shop=supermarket':'سوبرماركت','shop=convenience':'بقالة','shop=bakery':'مخبز','shop=butcher':'قصاب','shop=mobile_phone':'موبايلات','shop=clothes':'ملابس',
 'shop=car_repair':'تصليح سيارات','shop=car':'معرض سيارات','shop=car_parts':'أدوات احتياطية','shop=tyres':'إطارات','shop=hairdresser':'حلاق','shop=beauty':'صالون تجميل',
 'shop=electronics':'إلكترونيات','shop=furniture':'أثاث','shop=jewelry':'مجوهرات','shop=mall':'مول','shop=department_store':'متجر','shop=pastry':'حلويات','shop=confectionery':'حلويات',
 'shop=optician':'نظارات','shop=hardware':'عدد وأدوات','shop=greengrocer':'خضار وفواكه','shop=books':'مكتبة','shop=stationery':'قرطاسية','shop=cosmetics':'مستحضرات تجميل',
 'shop=perfumery':'عطور','shop=shoes':'أحذية','shop=computer':'حاسبات','shop=gift':'هدايا','shop=florist':'ورد','shop=tailor':'خياط','shop=laundry':'غسل ملابس','shop=dry_cleaning':'غسل ملابس',
 'tourism=hotel':'فندق','tourism=motel':'فندق','tourism=guest_house':'دار ضيافة','tourism=attraction':'معلم','tourism=museum':'متحف','tourism=viewpoint':'إطلالة','tourism=artwork':'نصب',
 'office=government':'دائرة حكومية','office=company':'شركة','office=ngo':'منظمة','office=lawyer':'محامي','office=educational_institution':'مؤسسة تعليمية','office=telecommunication':'اتصالات',
 'leisure=park':'متنزه','leisure=garden':'حديقة','leisure=stadium':'ملعب','leisure=pitch':'ملعب','leisure=sports_centre':'مركز رياضي','leisure=playground':'ألعاب أطفال','leisure=fitness_centre':'نادي رياضي',
 'historic=':'أثر','railway=station':'محطة قطار','aeroway=aerodrome':'مطار','place=neighbourhood':'حي','place=suburb':'حي','place=quarter':'حي','place=village':'قرية','place=hamlet':'قرية',
 'place=town':'مدينة','place=city':'مدينة','place=locality':'منطقة','building=':'مبنى','man_made=':'منشأة','natural=':'معلم طبيعي','landuse=':'منطقة','craft=':'حرفة','office=':'مكتب','shop=':'متجر','amenity=':'خدمة','tourism=':'سياحة','leisure=':'ترفيه','railway=':'سكة حديد','public_transport=':'موقف نقل','sport=':'رياضة','club=':'نادي','emergency=':'طوارئ','military=':'عسكري','government=':'دائرة حكومية','religion=':'ديني'}
def kname(kind,nm):
    if kind=='amenity=place_of_worship' and re.search(r'كنيس|كاتدرائ|دير ',nm): return 'كنيسة'
    if kind in AR: return AR[kind]
    k=kind.split('=')[0]+'='; return AR.get(k, kind if not kind.isascii() else 'مكان')
