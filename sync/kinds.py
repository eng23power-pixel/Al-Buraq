# -*- coding: utf-8 -*-
"""تحويل فئات Overture و Foursquare إلى أسماء أنواع عربية يفهمها البُراق (تظهر تحت اسم المكان ويُبحث بها)."""
OV = {
 'restaurant':'مطعم','fast_food_restaurant':'مطعم سريع','casual_eatery':'مطعم','cafe':'مقهى','coffee_shop':'مقهى','bakery':'مخبز',
 'dessert_shop':'حلويات','juice_bar':'عصائر','bar':'مقهى','food_and_beverage_store':'مواد غذائية','grocery_store':'بقالة','supermarket':'سوبرماركت',
 'convenience_store':'بقالة','butcher_shop':'قصاب','hospital':'مستشفى','health_care':'مركز صحي','specialized_health_care':'عيادة','dental_clinic':'طبيب أسنان',
 'diagnostics_imaging_or_lab_service':'مختبر','pharmacy_and_drug_store':'صيدلية','pharmacy':'صيدلية','surgery':'عيادة','vision_or_eye_care_clinic':'عيادة عيون',
 'reproductive_perinatal_and_womens_care':'عيادة نسائية','wellness_service':'مركز صحي','clinic':'عيادة','doctor':'عيادة','veterinarian':'بيطري','animal_or_pet_service':'بيطري',
 'place_of_learning':'مؤسسة تعليمية','education':'مؤسسة تعليمية','college_university':'جامعة','elementary_school':'مدرسة','high_school':'مدرسة','middle_school':'مدرسة',
 'school':'مدرسة','preschool':'روضة','specialty_school':'معهد','library':'مكتبة','hotel':'فندق','lodging':'فندق','motel':'فندق',
 'fashion_and_apparel_store':'ملابس','shopping':'متجر','shopping_mall':'مول','electronics_store':'إلكترونيات','mobile_phone_store':'موبايلات',
 'hardware_home_and_garden_store':'عدد وأدوات','furniture_store':'أثاث','jewelry_store':'مجوهرات','personal_care_and_beauty_store':'مستحضرات تجميل',
 'flowers_and_gifts_store':'هدايا وورد','books_music_and_video_store':'مكتبة','vehicle_parts_store':'أدوات احتياطية','auto_dealer':'معرض سيارات',
 'automotive_service':'تصليح سيارات','car_wash':'غسل سيارات','gas_station':'محطة وقود','fuel_station':'محطة وقود','parking':'موقف سيارات',
 'personal_or_beauty_service':'صالون تجميل','beauty_salon':'صالون تجميل','barber':'حلاق','gym':'نادي رياضي','sport_or_fitness_facility':'مركز رياضي',
 'stadium_arena':'ملعب','park':'متنزه','government_office':'دائرة حكومية','community_and_government':'دائرة حكومية','police_station':'مركز شرطة',
 'fire_station':'دفاع مدني','post_office':'بريد','courthouse':'محكمة','embassy':'سفارة','bank':'مصرف','atm':'صراف آلي','financial_service':'خدمات مالية',
 'money_transfer_service':'صيرفة','currency_exchange':'صيرفة','muslim_place_of_worship':'جامع','mosque':'جامع','christian_place_of_worship':'كنيسة','church':'كنيسة',
 'religious_organization':'مؤسسة دينية','place_of_worship':'جامع','cemetery':'مقبرة','historic_site':'أثر','museum':'متحف','monument':'نصب',
 'mountain':'جبل','river':'نهر','lake':'بحيرة','island':'جزيرة','airport':'مطار','bus_station':'كراج','train_station':'محطة قطار',
 'travel_service':'سفر وسياحة','real_estate_service':'مكتب عقار','professional_service':'خدمات','home_service':'خدمات منزلية','corporate_or_business_office':'شركة',
 'b2b_service':'شركة','b2b_office_and_professional_service':'شركة','manufacturer':'مصنع','supplier_or_distributor':'تجهيز','warehouse_club_store':'جملة',
 'building_or_construction_service':'مقاولات','media_service':'إعلام','event_or_party_service':'قاعة مناسبات','event_venue':'قاعة مناسبات','printing_service':'مطبعة',
 'technical_service':'خدمات فنية','design_service':'تصميم','social_or_community_service':'منظمة','civic_organization':'منظمة','arts_crafts_and_hobby_store':'متجر',
 'b2b_transportation_and_storage_service':'نقل وخزن','lawyer':'محامي','legal_service':'محامي','telecommunications_service':'اتصالات','internet_service_provider':'اتصالات',
}
KW = [('restaurant','مطعم'),('cafe','مقهى'),('coffee','مقهى'),('hospital','مستشفى'),('clinic','عيادة'),('dentist','طبيب أسنان'),('pharmac','صيدلية'),
      ('school','مدرسة'),('universit','جامعة'),('college','كلية'),('hotel','فندق'),('mosque','جامع'),('church','كنيسة'),('bank','مصرف'),
      ('fuel','محطة وقود'),('gas_station','محطة وقود'),('park','متنزه'),('store','متجر'),('shop','متجر'),('office','مكتب'),('service','خدمات')]

def ov_kind(cat, tx=None):
    for c in (cat, tx):
        if c and c in OV: return OV[c]
    c = (cat or tx or '')
    for k, v in KW:
        if k in c: return v
    return 'مكان'

FSQ = [  # أول تطابق من التسمية الهرمية لـ Foursquare (Dining and Drinking > Restaurant > ...)
 ('Pharmacy','صيدلية'),('Dentist','طبيب أسنان'),('Hospital','مستشفى'),('Medical Lab','مختبر'),('Doctor','عيادة'),('Medical Center','مركز صحي'),('Health and Medicine','عيادة'),
 ('Gas Station','محطة وقود'),('Car Wash','غسل سيارات'),('Automotive Repair','تصليح سيارات'),('Car Dealership','معرض سيارات'),('Automotive','سيارات'),
 ('Café','مقهى'),('Coffee','مقهى'),('Tea Room','مقهى'),('Bakery','مخبز'),('Dessert','حلويات'),('Juice','عصائر'),('Fast Food','مطعم سريع'),('Restaurant','مطعم'),('Dining and Drinking','مطعم'),
 ('Supermarket','سوبرماركت'),('Grocery','بقالة'),('Convenience','بقالة'),('Butcher','قصاب'),('Shopping Mall','مول'),('Mobile Phone','موبايلات'),('Electronics','إلكترونيات'),
 ('Clothing','ملابس'),('Jewelry','مجوهرات'),('Furniture','أثاث'),('Hardware','عدد وأدوات'),('Cosmetics','مستحضرات تجميل'),('Bookstore','مكتبة'),('Retail','متجر'),
 ('Mosque','جامع'),('Church','كنيسة'),('Shrine','مرقد'),('Cemetery','مقبرة'),('Hotel','فندق'),('Hostel','فندق'),('Lodging','فندق'),
 ('University','جامعة'),('College','كلية'),('Primary and Secondary School','مدرسة'),('High School','مدرسة'),('Elementary School','مدرسة'),('Preschool','روضة'),('Education','مؤسسة تعليمية'),
 ('Bank','مصرف'),('ATM','صراف آلي'),('Currency Exchange','صيرفة'),('Police','مركز شرطة'),('Fire Station','دفاع مدني'),('Post Office','بريد'),('Courthouse','محكمة'),
 ('Embassy','سفارة'),('Government','دائرة حكومية'),('Park','متنزه'),('Stadium','ملعب'),('Gym','نادي رياضي'),('Sports','مركز رياضي'),('Museum','متحف'),
 ('Historic','أثر'),('Monument','نصب'),('Airport','مطار'),('Bus Station','كراج'),('Train Station','محطة قطار'),('Parking','موقف سيارات'),
 ('Salon','صالون تجميل'),('Barber','حلاق'),('Wedding','قاعة مناسبات'),('Event Space','قاعة مناسبات'),('Real Estate','مكتب عقار'),('Lawyer','محامي'),
 ('Office','مكتب'),('Business and Professional Services','خدمات'),('Landmarks and Outdoors','معلم'),('Arts and Entertainment','ترفيه'),('Travel and Transportation','نقل'),
]

def fsq_kind(labels):
    s = ' | '.join(labels or [])
    for k, v in FSQ:
        if k in s: return v
    return 'مكان'
