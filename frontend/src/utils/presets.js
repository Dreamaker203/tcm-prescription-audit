export const PRESETS = {
  shiba: {
    label: '十八反示例',
    patient: { name:'张三', age:45, gender:'male', is_pregnant:false },
    herbs: [
      { name:'甘草', dosage:10, processing:'' },
      { name:'甘遂', dosage:1,  processing:'' },
      { name:'茯苓', dosage:15, processing:'' },
    ]
  },
  overdose: {
    label: '附子超量',
    patient: { name:'李四', age:60, gender:'male', is_pregnant:false },
    herbs: [
      { name:'附子', dosage:60, processing:'先煎' },
      { name:'黄芪', dosage:20, processing:'' },
    ]
  },
  pregnancy: {
    label: '妊娠禁忌',
    patient: { name:'王芳', age:28, gender:'female', is_pregnant:true },
    herbs: [
      { name:'麝香',  dosage:0.05, processing:'' },
      { name:'三棱',  dosage:6,    processing:'' },
      { name:'当归',  dosage:10,   processing:'' },
    ]
  },
  normal: {
    label: '正常处方',
    patient: { name:'赵六', age:35, gender:'male', is_pregnant:false },
    herbs: [
      { name:'黄芪', dosage:15, processing:'' },
      { name:'当归', dosage:10, processing:'' },
      { name:'茯苓', dosage:12, processing:'' },
      { name:'甘草', dosage:6,  processing:'' },
    ]
  },
  toxic: {
    label: '毒性药材',
    patient: { name:'孙七', age:52, gender:'male', is_pregnant:false },
    herbs: [
      { name:'朱砂', dosage:1.5, processing:'' },
      { name:'雄黄', dosage:0.8, processing:'' },
      { name:'黄连', dosage:6,   processing:'' },
    ]
  }
}

export const CROSS_PRESET = {
  label: '附子×半夏（跨处方十八反）',
  patient: { name:'王五', age:50, gender:'male', is_pregnant:false },
  herbsA: [
    { name:'附子', dosage:10, processing:'先煎' },
    { name:'黄芪', dosage:15, processing:'' },
  ],
  herbsB: [
    { name:'半夏', dosage:9,  processing:'' },
    { name:'茯苓', dosage:12, processing:'' },
  ]
}

export const BATCH_DEMO = [
  { patient:'张三', gender:'male',   age:45, is_pregnant:false, herbs:[{name:'甘草',dosage:10,processing:''},{name:'甘遂',dosage:1,processing:''}] },
  { patient:'李四', gender:'male',   age:60, is_pregnant:false, herbs:[{name:'附子',dosage:60,processing:'先煎'},{name:'黄芪',dosage:20,processing:''}] },
  { patient:'王芳', gender:'female', age:28, is_pregnant:true,  herbs:[{name:'麝香',dosage:0.05,processing:''},{name:'当归',dosage:10,processing:''}] },
  { patient:'赵六', gender:'male',   age:35, is_pregnant:false, herbs:[{name:'黄芪',dosage:15,processing:''},{name:'茯苓',dosage:12,processing:''},{name:'甘草',dosage:6,processing:''}] },
  { patient:'钱七', gender:'male',   age:52, is_pregnant:false, herbs:[{name:'附子',dosage:10,processing:'先煎'},{name:'人参',dosage:8,processing:''}] },
  { patient:'孙八', gender:'female', age:42, is_pregnant:false, herbs:[{name:'朱砂',dosage:1.5,processing:''},{name:'黄连',dosage:6,processing:''}] },
]

export const HERBS_DEMO = [
  { name:'甘草', pinyin:'Gān Cǎo', max_dosage:15, is_toxic:false, pregnancy_safe:true, effects:'补脾益气，清热解毒，调和诸药', contraindications:'十八反：不与甘遂、大戟、芫花、海藻同用' },
  { name:'附子', pinyin:'Fù Zǐ',   max_dosage:15, is_toxic:true,  pregnancy_safe:false, effects:'回阳救逆，补火助阳，散寒止痛', contraindications:'十八反：不与半夏、贝母同用；孕妇禁用' },
  { name:'甘遂', pinyin:'Gān Suì', max_dosage:1.5, is_toxic:true, pregnancy_safe:false, effects:'泻水逐饮，消肿散结', contraindications:'十八反：不与甘草同用；孕妇禁用' },
  { name:'半夏', pinyin:'Bàn Xià', max_dosage:10, is_toxic:true,  pregnancy_safe:false, effects:'燥湿化痰，降逆止呕，消痞散结', contraindications:'十八反：不与附子同用；孕妇慎用' },
  { name:'人参', pinyin:'Rén Shēn',max_dosage:10, is_toxic:false, pregnancy_safe:true,  effects:'大补元气，复脉固脱，补脾益肺', contraindications:'十九畏：不与五灵脂同用' },
  { name:'黄芪', pinyin:'Huáng Qí',max_dosage:30, is_toxic:false, pregnancy_safe:true,  effects:'补气升阳，固表止汗，利水消肿', contraindications:'表实邪盛慎用' },
  { name:'茯苓', pinyin:'Fú Líng', max_dosage:20, is_toxic:false, pregnancy_safe:true,  effects:'利水渗湿，健脾宁心', contraindications:'虚寒精滑者慎用' },
  { name:'当归', pinyin:'Dāng Guī',max_dosage:15, is_toxic:false, pregnancy_safe:false, effects:'补血活血，调经止痛，润肠通便', contraindications:'孕妇慎用；月经过多者慎用' },
  { name:'朱砂', pinyin:'Zhū Shā', max_dosage:0.5,is_toxic:true,  pregnancy_safe:false, effects:'清心镇惊，安神解毒', contraindications:'孕妇禁用；不可火煅；不宜久服' },
  { name:'麝香', pinyin:'Shè Xiāng',max_dosage:0.1,is_toxic:false,pregnancy_safe:false,effects:'开窍醒神，活血通经，消肿止痛', contraindications:'孕妇禁用' },
  { name:'黄连', pinyin:'Huáng Lián',max_dosage:10,is_toxic:false,pregnancy_safe:true, effects:'清热燥湿，泻火解毒', contraindications:'脾胃虚寒者慎用' },
  { name:'大黄', pinyin:'Dà Huáng', max_dosage:15,is_toxic:false, pregnancy_safe:false, effects:'泻下攻积，清热泻火，解毒活血', contraindications:'孕妇及月经期慎用' },
]
