# Admin Panel Setup (Firebase)

## 1. Firebase project
1. https://console.firebase.google.com/ खोलें और नया project बनाएं।
2. Project Overview → Add app → Web चुनें। App nickname दें और Firebase config कॉपी करें।
3. GitHub repository में `firebase-config.js` खोलें और placeholder values को अपनी config से बदलें। इस config में कोई password नहीं होता।

## 2. Login account
1. Firebase → Authentication → Get started → Sign-in method → Email/Password enable करें।
2. Authentication → Users → Add user से अपना admin email/password बनाएं।
3. उस user का UID कॉपी करें।

## 3. Firestore
1. Firestore Database → Create database करें।
2. Rules tab में नीचे के rules paste करें। `REPLACE_WITH_YOUR_ADMIN_UID` की जगह अपने admin UID को डालें और Publish करें:

```javascript
rules_version = '2';
service cloud.firestore {
  match /databases/{database}/documents {
    function isAdmin() {
      return request.auth != null && request.auth.uid == "REPLACE_WITH_YOUR_ADMIN_UID";
    }
    match /jobs/{jobId} {
      allow read: if true;
      allow create, update, delete: if isAdmin();
    }
  }
}
```

## 4. इस्तेमाल
GitHub Pages पर `/admin.html` खोलें, उसी email/password से login करें और भर्ती जोड़ें। भर्ती Firestore में save होगी। Public read enabled है; केवल ऊपर तय admin UID को create/update/delete की अनुमति है।

## जरूरी
- अभी वेबसाइट की public listing `jobs.json` पढ़ती है। Firestore में जोड़ी गई भर्ती को homepage और Latest Jobs पर live दिखाने के लिए अगला integration update आवश्यक है।
- Firebase config public हो सकती है; सुरक्षा Firestore Rules और Admin UID से आती है। Admin password या service-account key कभी GitHub में न डालें।
- आवेदन लिंक और नोटिफिकेशन केवल official source से verify करके publish करें।
