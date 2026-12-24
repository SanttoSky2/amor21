package br.santto.amor21

import android.Manifest
import android.app.Activity
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Bundle
import android.speech.RecognitionListener
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import android.speech.tts.TextToSpeech
import android.webkit.JavascriptInterface
import android.webkit.PermissionRequest
import android.webkit.ValueCallback
import android.webkit.WebChromeClient
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import android.webkit.GeolocationPermissions
import java.util.Locale

class MainActivity : Activity(), TextToSpeech.OnInitListener {
    private lateinit var web: WebView
    private var tts: TextToSpeech? = null
    private var ttsPronto = false
    private var filaFala: Triple<String, Float, Float>? = null
    private var recognizer: SpeechRecognizer? = null
    private var fileCallback: ValueCallback<Array<Uri>>? = null

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        tts = TextToSpeech(this, this)
        web = WebView(this)
        setContentView(web)
        val s = web.settings
        s.javaScriptEnabled = true
        s.domStorageEnabled = true
        s.mediaPlaybackRequiresUserGesture = false
        s.allowFileAccess = true
        s.setGeolocationEnabled(true)
        @Suppress("DEPRECATION") s.allowUniversalAccessFromFileURLs = true
        @Suppress("DEPRECATION") s.allowFileAccessFromFileURLs = true
        s.loadWithOverviewMode = true
        s.useWideViewPort = true
        web.addJavascriptInterface(Ponte(), "Amor21Native")
        web.webViewClient = object : WebViewClient() {
            override fun shouldOverrideUrlLoading(v: WebView, req: WebResourceRequest): Boolean {
                val u = req.url.toString()
                if (u.startsWith("file:///android_asset/")) return false
                // Links externos (ajuda etc.) abrem fora; o app fica no Amor 21.
                try { startActivity(Intent(Intent.ACTION_VIEW, req.url)) } catch (_: Exception) {}
                return true
            }
        }
        web.webChromeClient = object : WebChromeClient() {
            override fun onPermissionRequest(request: PermissionRequest) {
                runOnUiThread {
                    val faltam = mutableListOf<String>()
                    if (request.resources.contains(PermissionRequest.RESOURCE_VIDEO_CAPTURE) &&
                        checkSelfPermission(Manifest.permission.CAMERA) != PackageManager.PERMISSION_GRANTED)
                        faltam.add(Manifest.permission.CAMERA)
                    if (request.resources.contains(PermissionRequest.RESOURCE_AUDIO_CAPTURE) &&
                        checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED)
                        faltam.add(Manifest.permission.RECORD_AUDIO)
                    if (faltam.isNotEmpty()) requestPermissions(faltam.toTypedArray(), 21)
                    request.grant(request.resources)
                }
            }
            override fun onGeolocationPermissionsShowPrompt(origin: String, callback: GeolocationPermissions.Callback) {
                if (checkSelfPermission(Manifest.permission.ACCESS_FINE_LOCATION) != PackageManager.PERMISSION_GRANTED)
                    requestPermissions(arrayOf(Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.ACCESS_COARSE_LOCATION), 24)
                callback.invoke(origin, true, false)
            }
            override fun onShowFileChooser(
                v: WebView, callback: ValueCallback<Array<Uri>>,
                params: FileChooserParams
            ): Boolean {
                fileCallback?.onReceiveValue(null)
                fileCallback = callback
                val intent = params.createIntent()
                intent.addCategory(Intent.CATEGORY_OPENABLE)
                intent.type = "image/*"
                return try {
                    @Suppress("DEPRECATION") startActivityForResult(intent, 22); true
                } catch (_: Exception) { fileCallback = null; false }
            }
        }
        if (savedInstanceState == null) web.loadUrl("file:///android_asset/index.html")
        else web.restoreState(savedInstanceState)
    }

    override fun onInit(status: Int) {
        if (status == TextToSpeech.SUCCESS) {
            tts?.language = Locale("pt", "BR")
            ttsPronto = true
            filaFala?.let { falar(it.first, it.second, it.third) }
            filaFala = null
        }
    }

    private fun falar(texto: String, rate: Float, pitch: Float) {
        if (!ttsPronto) { filaFala = Triple(texto, rate, pitch); return }
        tts?.setSpeechRate(rate.coerceIn(0.5f, 1.5f))
        tts?.setPitch(pitch.coerceIn(0.5f, 1.8f))
        tts?.speak(texto, TextToSpeech.QUEUE_FLUSH, null, "amor21")
    }

    inner class Ponte {
        @JavascriptInterface
        fun speak(texto: String, rate: Double, pitch: Double, voz: Int) {
            runOnUiThread { falar(texto, rate.toFloat(), pitch.toFloat()) }
        }
        @JavascriptInterface
        fun stopSpeak() { runOnUiThread { tts?.stop() } }
        @JavascriptInterface
        fun startRecognition() { runOnUiThread { ouvir() } }
    }

    private fun ouvir() {
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(arrayOf(Manifest.permission.RECORD_AUDIO), 23)
            web.evaluateJavascript("window.__amor21SRError&&window.__amor21SRError()", null)
            return
        }
        if (!SpeechRecognizer.isRecognitionAvailable(this)) {
            web.evaluateJavascript("window.__amor21SRError&&window.__amor21SRError()", null)
            return
        }
        recognizer?.destroy()
        recognizer = SpeechRecognizer.createSpeechRecognizer(this)
        recognizer?.setRecognitionListener(object : RecognitionListener {
            override fun onResults(results: Bundle) {
                val txt = results.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)
                    ?.firstOrNull().orEmpty()
                val esc = txt.replace("\\", "\\\\").replace("'", "\\'")
                web.evaluateJavascript("window.__amor21SRResult&&window.__amor21SRResult('$esc')", null)
            }
            override fun onError(error: Int) {
                web.evaluateJavascript("window.__amor21SRError&&window.__amor21SRError()", null)
            }
            override fun onReadyForSpeech(p: Bundle?) {}
            override fun onBeginningOfSpeech() {}
            override fun onRmsChanged(v: Float) {}
            override fun onBufferReceived(b: ByteArray?) {}
            override fun onEndOfSpeech() {}
            override fun onPartialResults(p: Bundle?) {}
            override fun onEvent(t: Int, p: Bundle?) {}
        })
        val intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
            putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
            putExtra(RecognizerIntent.EXTRA_LANGUAGE, "pt-BR")
            putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, false)
        }
        recognizer?.startListening(intent)
    }

    @Deprecated("Deprecated in Java")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (requestCode == 22) {
            val uris = if (resultCode == RESULT_OK && data?.data != null) arrayOf(data.data!!) else null
            fileCallback?.onReceiveValue(uris)
            fileCallback = null
        }
    }

    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        web.saveState(outState)
    }

    @Deprecated("Deprecated in Java")
    override fun onBackPressed() {
        if (web.canGoBack()) web.goBack() else super.onBackPressed()
    }

    override fun onDestroy() {
        tts?.stop(); tts?.shutdown()
        recognizer?.destroy()
        web.destroy()
        super.onDestroy()
    }
}
