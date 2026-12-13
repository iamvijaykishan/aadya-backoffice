import { createContext, useContext, useState } from 'react'

// Interface words in English, Malayalam and Hindi. Missing keys fall back to English.
const T = {
  en: {
    visibility: 'AI Visibility', visOverview: 'Overview', visAnswers: 'AI answers', visFixes: 'Fix list', visAudit: 'Store audit',
    roster: 'Staff Schedule', social: 'Content Publishing', settings: 'Settings', signOut: 'Sign out',
    week: 'Week', leave: 'Leave and comp-offs', calendar: 'Store calendar', staff: 'Staff', rules: 'Rules and sites',
    pipeline: 'Pipeline', socialCalendar: 'Calendar', queue: 'Queue and best times', library: 'Media library',
    publish: 'Publish roster', republish: 'Publish changes', generate: 'Rebuild from rules', travel: 'Auto charges',
    shortages: 'Short-staffed', moves: 'Moves', off: 'Off', closed: 'Closed', today: 'Today', save: 'Save', add: 'Add',
    cancel: 'Cancel', delete: 'Delete', approve: 'Approve', reject: 'Reject', inReview: 'In review',
    rejected: 'Rejected, with editor', approved: 'Approved stack', published: 'Published', upload: 'Upload reel',
    publishNow: 'Publish now', fixedTime: 'Fixed time', autopilot: 'Autopilot', caption: 'Caption',
    signInTitle: 'Sign in to AADYA back office', signInHint: 'Use the AADYA Google account.',
    reworkTitle: 'Rework requests', uploadFixed: 'Upload fixed version', download: 'Download reel', uploadNew: 'Upload a new reel',
    leaveFor: 'Who', from: 'From', to: 'To', reason: 'Reason', dayType: 'Day type', site: 'Site', allSites: 'All sites',
    connections: 'Connections', preview: 'Preview', status: 'Status', home: 'Home site', phone: 'WhatsApp number'
  },
  ml: {
    visibility: 'AI വിസിബിലിറ്റി', visOverview: 'അവലോകനം', visAnswers: 'AI ഉത്തരങ്ങൾ', visFixes: 'ചെയ്യേണ്ടവ', visAudit: 'സ്റ്റോർ ഓഡിറ്റ്',
    roster: 'സ്റ്റാഫ് ഷെഡ്യൂൾ', social: 'കണ്ടന്റ് പബ്ലിഷിംഗ്', settings: 'ക്രമീകരണങ്ങൾ', signOut: 'സൈൻ ഔട്ട്',
    week: 'ആഴ്ച', leave: 'അവധിയും കോമ്പ്-ഓഫും', calendar: 'കട കലണ്ടർ', staff: 'സ്റ്റാഫ്', rules: 'നിയമങ്ങളും സ്ഥലങ്ങളും',
    pipeline: 'പൈപ്പ്‌ലൈൻ', socialCalendar: 'കലണ്ടർ', queue: 'ക്യൂവും മികച്ച സമയവും', library: 'മീഡിയ ലൈബ്രറി',
    publish: 'റോസ്റ്റർ അയയ്ക്കുക', republish: 'മാറ്റങ്ങൾ അയയ്ക്കുക', generate: 'നിയമപ്രകാരം വീണ്ടും തയ്യാറാക്കുക', travel: 'ഓട്ടോ ചാർജ്',
    shortages: 'ആളുകുറവ്', moves: 'മാറ്റങ്ങൾ', off: 'അവധി', closed: 'അടച്ചിരിക്കുന്നു', today: 'ഇന്ന്', save: 'സേവ് ചെയ്യുക', add: 'ചേർക്കുക',
    cancel: 'റദ്ദാക്കുക', delete: 'നീക്കം ചെയ്യുക', approve: 'അംഗീകരിക്കുക', reject: 'തിരിച്ചയയ്ക്കുക', inReview: 'പരിശോധനയിൽ',
    rejected: 'എഡിറ്ററുടെ പക്കൽ', approved: 'അംഗീകരിച്ചവ', published: 'പ്രസിദ്ധീകരിച്ചവ', upload: 'റീൽ അപ്‌ലോഡ്',
    publishNow: 'ഇപ്പോൾ പോസ്റ്റ് ചെയ്യുക', fixedTime: 'നിശ്ചിത സമയം', autopilot: 'ഓട്ടോപൈലറ്റ്', caption: 'ക്യാപ്ഷൻ',
    signInTitle: 'AADYA ബാക്ക് ഓഫീസിലേക്ക് സൈൻ ഇൻ', signInHint: 'AADYA ഗൂഗിൾ അക്കൗണ്ട് ഉപയോഗിക്കുക.',
    reworkTitle: 'തിരുത്തേണ്ടവ', uploadFixed: 'തിരുത്തിയത് അപ്‌ലോഡ് ചെയ്യുക', download: 'റീൽ ഡൗൺലോഡ്', uploadNew: 'പുതിയ റീൽ അപ്‌ലോഡ്',
    leaveFor: 'ആർക്ക്', from: 'മുതൽ', to: 'വരെ', reason: 'കാരണം', dayType: 'ദിവസത്തിന്റെ തരം', site: 'സ്ഥലം', allSites: 'എല്ലാ സ്ഥലങ്ങളും',
    connections: 'കണക്ഷനുകൾ', preview: 'പ്രിവ്യൂ', status: 'നില', home: 'സ്വന്തം സ്ഥലം', phone: 'വാട്‌സ്ആപ്പ് നമ്പർ'
  },
  hi: {
    visibility: 'AI विज़िबिलिटी', visOverview: 'सारांश', visAnswers: 'AI जवाब', visFixes: 'सुधार सूची', visAudit: 'स्टोर ऑडिट',
    roster: 'स्टाफ शेड्यूल', social: 'कंटेंट पब्लिशिंग', settings: 'सेटिंग्स', signOut: 'साइन आउट',
    week: 'सप्ताह', leave: 'छुट्टी और कॉम्प-ऑफ', calendar: 'स्टोर कैलेंडर', staff: 'स्टाफ', rules: 'नियम और स्थान',
    pipeline: 'पाइपलाइन', socialCalendar: 'कैलेंडर', queue: 'कतार और सबसे अच्छा समय', library: 'मीडिया लाइब्रेरी',
    publish: 'रोस्टर भेजें', republish: 'बदलाव भेजें', generate: 'नियमों से फिर बनाएं', travel: 'ऑटो खर्च',
    shortages: 'स्टाफ कम', moves: 'बदलाव', off: 'छुट्टी', closed: 'बंद', today: 'आज', save: 'सेव करें', add: 'जोड़ें',
    cancel: 'रद्द करें', delete: 'हटाएं', approve: 'मंज़ूर करें', reject: 'वापस भेजें', inReview: 'जांच में',
    rejected: 'एडिटर के पास', approved: 'मंज़ूर रील्स', published: 'पोस्ट हो चुकी', upload: 'रील अपलोड करें',
    publishNow: 'अभी पोस्ट करें', fixedTime: 'तय समय', autopilot: 'ऑटोपायलट', caption: 'कैप्शन',
    signInTitle: 'AADYA बैक ऑफिस में साइन इन करें', signInHint: 'AADYA गूगल अकाउंट का उपयोग करें।',
    reworkTitle: 'सुधार के लिए', uploadFixed: 'सुधरा हुआ वर्ज़न अपलोड करें', download: 'रील डाउनलोड करें', uploadNew: 'नई रील अपलोड करें',
    leaveFor: 'किसके लिए', from: 'से', to: 'तक', reason: 'कारण', dayType: 'दिन का प्रकार', site: 'स्थान', allSites: 'सभी स्थान',
    connections: 'कनेक्शन', preview: 'प्रीव्यू', status: 'स्थिति', home: 'मुख्य स्थान', phone: 'व्हाट्सऐप नंबर'
  }
}

const Ctx = createContext({ lang: 'en', t: (k) => k, setLang: () => {} })

function initial() {
  try { return localStorage.getItem('aadya-lang') || 'en' } catch { return 'en' }
}

export function I18nProvider({ children }) {
  const [lang, setLangState] = useState(initial)
  const setLang = (l) => { setLangState(l); try { localStorage.setItem('aadya-lang', l) } catch { /* private mode */ } }
  const t = (k) => (T[lang] && T[lang][k]) || T.en[k] || k
  return <Ctx.Provider value={{ lang, t, setLang }}>{children}</Ctx.Provider>
}

export const useT = () => useContext(Ctx)
export const LANGS = [['en', 'EN'], ['ml', 'മല'], ['hi', 'हि']]
