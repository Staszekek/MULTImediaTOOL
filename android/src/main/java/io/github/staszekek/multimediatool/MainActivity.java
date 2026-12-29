package io.github.staszekek.multimediatool;

import android.Manifest;
import android.app.Activity;
import android.app.AlertDialog;
import android.app.UiModeManager;
import android.content.ActivityNotFoundException;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.view.View;
import android.webkit.JavascriptInterface;
import android.webkit.JsResult;
import android.webkit.MimeTypeMap;
import android.webkit.RenderProcessGoneDetail;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.TextView;

import androidx.core.content.FileProvider;

import org.json.JSONObject;

import java.io.File;

/** Okno aplikacji: strona programu, a zanim serwer wstanie - ekran startu. */
public class MainActivity extends Activity {
    private static final int PICK = 1;

    private final Handler handler = new Handler(Looper.getMainLooper());
    private WebView web;
    private String loaded;   // adres wczytanej strony; nowy start serwera = nowy adres
    private boolean ready;
    private String shared;   // tekst z "Udostępnij" w innej aplikacji, czeka na stronę
    private ValueCallback<Uri[]> picked;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        setContentView(R.layout.main);
        web = findViewById(R.id.web);
        web.setBackgroundColor(getColor(R.color.bg));
        web.getSettings().setJavaScriptEnabled(true);
        web.getSettings().setDomStorageEnabled(true);
        web.getSettings().setMediaPlaybackRequiresUserGesture(false);  // bez tego "Odtwórz" tylko pokazuje odtwarzacz i trzeba dotknąć drugi raz
        web.addJavascriptInterface(new Phone(), "Phone");
        web.setWebViewClient(new Client());
        web.setWebChromeClient(new Chrome());
        findViewById(R.id.retry).setOnClickListener(v -> {
            ServerService.error = null;
            check();
        });
        if (state != null) return;
        take(getIntent());
        if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED)
            requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, 0);
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        take(intent);
    }

    private void take(Intent intent) {
        if (Intent.ACTION_SEND.equals(intent.getAction())) shared = intent.getStringExtra(Intent.EXTRA_TEXT);
    }

    @Override
    protected void onStart() {
        super.onStart();
        ServerService.visible = true;
        ServerService.error = null;  // otwarcie aplikacji = nowa próba
        web.onResume();
        check();
    }

    @Override
    protected void onStop() {
        super.onStop();
        ServerService.visible = false;
        web.onPause();
        handler.removeCallbacksAndMessages(null);
    }

    @Override
    protected void onDestroy() {
        super.onDestroy();
        web.destroy();
    }

    @Override
    public void onBackPressed() {
        moveTaskToBack(true);  // strona zostaje w pamięci, powrót jest natychmiastowy
    }

    /** Dopóki aplikacja jest na ekranie: pilnuje serwera i pokazuje stronę, ekran startu albo błąd. */
    private void check() {
        handler.removeCallbacksAndMessages(null);
        String url = ServerService.url, error = ServerService.error;
        if (url == null && error == null) {
            try {
                startService(new Intent(this, ServerService.class));
            } catch (IllegalStateException e) {  // ekran jeszcze zgaszony - następna próba za chwilę
            }
        }
        if (url != null && !url.equals(loaded)) {
            loaded = url;
            ready = false;
            web.loadUrl(url);
        }
        boolean up = url != null && ready;
        show(R.id.web, error == null);  // strona rysuje się pod ekranem startu
        show(R.id.start, !up);
        show(R.id.busy, error == null);
        show(R.id.retry, error != null);
        show(R.id.details, error != null);
        ((TextView) findViewById(R.id.text)).setText(error == null ? R.string.starting : R.string.start_failed);
        ((TextView) findViewById(R.id.details)).setText(error);
        if (up && shared != null) {
            web.evaluateJavascript("fromPhone(" + JSONObject.quote(shared) + ")", null);
            shared = null;
        }
        if (error == null) handler.postDelayed(this::check, up ? 1000 : 200);  // ekran błędu stoi, żeby dało się zaznaczyć tekst
    }

    private void show(int id, boolean on) {
        findViewById(id).setVisibility(on ? View.VISIBLE : View.GONE);
    }

    @Override
    protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data);
        if (request != PICK || picked == null) return;
        Uri[] files = null;
        if (result == RESULT_OK && data != null) {
            ClipData many = data.getClipData();
            files = new Uri[many != null ? many.getItemCount() : 1];
            for (int i = 0; i < files.length; i++) files[i] = many != null ? many.getItemAt(i).getUri() : data.getData();
        }
        picked.onReceiveValue(files);
        picked = null;
    }

    private void launch(Intent intent) {
        try {
            startActivity(intent);
        } catch (ActivityNotFoundException e) {  // systemowe okno samo powie, że nie ma czym otworzyć
            startActivity(Intent.createChooser(intent, null));
        }
    }

    private class Client extends WebViewClient {
        @Override
        public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
            Uri to = request.getUrl();
            if (to.getAuthority() != null && to.getAuthority().equals(Uri.parse(loaded).getAuthority())) return false;
            if ("https".equals(to.getScheme()) || "http".equals(to.getScheme())) launch(new Intent(Intent.ACTION_VIEW, to));
            return true;  // obce strony tylko w przeglądarce - tu miałyby dostęp do obiektu Phone
        }

        @Override
        public void onPageFinished(WebView view, String url) {
            view.postVisualStateCallback(0, new WebView.VisualStateCallback() {  // wczytana to jeszcze nie narysowana: bez tego przez chwilę widać pusty ekran
                @Override
                public void onComplete(long id) {
                    ready = true;
                    if (ServerService.visible) check();
                }
            });
        }

        @Override
        public boolean onRenderProcessGone(WebView view, RenderProcessGoneDetail detail) {
            if (ServerService.visible) recreate();
            else finish();
            return true;  // bez tego brak pamięci dla strony zamykałby całą aplikację razem z pobieraniem
        }
    }

    private class Chrome extends WebChromeClient {
        @Override
        public boolean onJsConfirm(WebView view, String url, String message, JsResult result) {
            new AlertDialog.Builder(MainActivity.this)
                    .setMessage(message)
                    .setPositiveButton(android.R.string.ok, (d, w) -> result.confirm())
                    .setNegativeButton(android.R.string.cancel, (d, w) -> result.cancel())
                    .setOnCancelListener(d -> result.cancel())
                    .show();
            return true;
        }

        @Override
        public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> callback, FileChooserParams params) {
            if (picked != null) picked.onReceiveValue(null);
            picked = callback;
            startActivityForResult(new Intent(Intent.ACTION_GET_CONTENT)
                    .addCategory(Intent.CATEGORY_OPENABLE)
                    .setType("*/*")
                    .putExtra(Intent.EXTRA_MIME_TYPES, new String[]{"video/*", "audio/*"})
                    .putExtra(Intent.EXTRA_ALLOW_MULTIPLE, params.getMode() == FileChooserParams.MODE_OPEN_MULTIPLE), PICK);
            return true;
        }
    }

    /** To, czego strona w telefonie nie zrobi sama; wywołania są w web/index.html. */
    private class Phone {
        private final ClipboardManager clipboard = getSystemService(ClipboardManager.class);

        @JavascriptInterface
        public String paste() {
            ClipData clip = clipboard.getPrimaryClip();
            return clip == null ? "" : clip.getItemAt(0).coerceToText(MainActivity.this).toString();
        }

        /** Pasek stanu, okna pytań i ekran startu idą za motywem wybranym na stronie; Android 11 tego nie umie i zostaje przy systemowym. */
        @JavascriptInterface
        public void theme(String name) {
            if (Build.VERSION.SDK_INT < 31) return;
            getSystemService(UiModeManager.class).setApplicationNightMode(name.equals("dark") ? UiModeManager.MODE_NIGHT_YES
                    : name.equals("light") ? UiModeManager.MODE_NIGHT_NO : UiModeManager.MODE_NIGHT_AUTO);  // AUTO = jak w systemie
        }

        @JavascriptInterface
        public boolean share(String kind, String name) {
            return send(Intent.ACTION_SEND, kind, name);
        }

        @JavascriptInterface
        public boolean open(String kind, String name) {
            return send(Intent.ACTION_VIEW, kind, name);
        }

        /** false = pliku już nie ma (usunięty poza aplikacją), strona odświeży listę. */
        private boolean send(String action, String kind, String name) {
            File file = kind.equals("video") ? new File(ServerService.gallery, name) : new File(ServerService.media, kind + "/" + name);
            if (!file.isFile()) return false;
            Uri uri = FileProvider.getUriForFile(MainActivity.this, getPackageName() + ".files", file);
            String type = MimeTypeMap.getSingleton().getMimeTypeFromExtension(name.substring(name.lastIndexOf('.') + 1).toLowerCase());
            Intent intent = new Intent(action).setDataAndType(uri, type != null ? type : kind + "/*").addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
            if (action.equals(Intent.ACTION_SEND)) {
                intent.putExtra(Intent.EXTRA_STREAM, uri).setClipData(ClipData.newRawUri(null, uri));
                intent = Intent.createChooser(intent, null);
            }
            launch(intent);
            return true;
        }
    }
}
