package io.github.staszekek.multimediatool;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.ServiceInfo;
import android.os.Environment;
import android.os.IBinder;
import android.os.PowerManager;
import android.os.SystemClock;
import android.system.Os;
import android.util.Log;

import com.yausername.ffmpeg.FFmpeg;
import com.yausername.youtubedl_android.YoutubeDL;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.File;
import java.io.IOException;
import java.io.InputStreamReader;
import java.net.HttpURLConnection;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.net.URL;
import java.nio.file.Files;
import java.nio.file.StandardCopyOption;
import java.util.ArrayDeque;
import java.util.Deque;
import java.util.HashSet;
import java.util.Map;
import java.util.Set;
import java.util.UUID;
import java.util.concurrent.TimeUnit;
import java.util.stream.Collectors;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;

/**
 * Serwer programu (web/app.py, ten sam co na komputerze) jako osobny proces.
 * Działa, dopóki aplikacja jest na ekranie albo trwa zadanie - wtedy z powiadomieniem, żeby Android go nie zamknął.
 */
public class ServerService extends Service {
    static volatile File media;       // zwykły folder w Pobranych: muzykę widać w odtwarzaczach i menedżerze plików
    static volatile File gallery;     // filmy: folder w Movies, galeria pokazuje go jako album
    static volatile String url;       // adres strony, gdy serwer odpowiada
    static volatile String error;     // koniec dziennika, gdy serwer padł
    static volatile boolean visible;  // aplikacja jest na ekranie

    private static final String TAG = "MULTImediaTOOL";
    private static final int IDLE_MS = 60_000;

    private Thread worker;            // null = serwer ma nie działać
    private int lastStart;
    private final Set<Integer> active = new HashSet<>();  // trwające zadania; o końcu każdego powie powiadomienie
    private boolean foreground;
    private int shown;
    private NotificationManager notifications;
    private PowerManager.WakeLock awake;

    @Override
    public void onCreate() {
        notifications = getSystemService(NotificationManager.class);
        notifications.createNotificationChannel(
                new NotificationChannel(TAG, getString(R.string.working), NotificationManager.IMPORTANCE_LOW));
        awake = getSystemService(PowerManager.class).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, TAG + ":zadania");
        awake.setReferenceCounted(false);
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    @Override
    public synchronized int onStartCommand(Intent intent, int flags, int startId) {
        lastStart = startId;
        if (worker == null) {
            worker = new Thread(this::work, "serwer");
            worker.start();
        }
        return START_NOT_STICKY;
    }

    @Override
    public synchronized void onDestroy() {  // system zamyka usługę bez zadań minutę po wyjściu z aplikacji
        if (worker == null) return;
        url = null;
        worker.interrupt();
        worker = null;
    }

    private void work() {
        Deque<String> log = new ArrayDeque<>();
        Process server = null;
        try {
            String key = UUID.randomUUID().toString();  // 127.0.0.1 widzą wszystkie aplikacje w telefonie, wpuszczamy tylko z kluczem
            int port = freePort();
            server = launch(this, prepare(this), port, key, log);
            String home = "http://127.0.0.1:" + port;
            while (server.isAlive() && !answers(home, key)) Thread.sleep(100);
            scan(gallery);  // filmy przeniesione z Pobranych (move_to_gallery w web/app.py)
            long used = SystemClock.elapsedRealtime();
            boolean busy = false;
            while (server.isAlive()) {
                synchronized (this) {
                    if (worker != Thread.currentThread()) return;
                    url = home + "/?k=" + key;
                    if (visible || busy) {
                        used = SystemClock.elapsedRealtime();
                    } else if (SystemClock.elapsedRealtime() - used > IDLE_MS) {
                        end(server);  // jeszcze pod blokadą: następny start dostanie wolny ten sam port
                        finish(null);
                        return;
                    }
                }
                try {
                    busy = poll(new JSONArray(get(home + "/api/jobs", key)));
                } catch (IOException | JSONException e) {  // serwer zajęty - następna próba za sekundę
                    Log.w(TAG, "zadania: " + e);
                }
                Thread.sleep(1000);
            }
        } catch (InterruptedException e) {  // onDestroy
        } catch (Exception e) {
            Log.e(TAG, "serwer", e);
            synchronized (log) {
                log.add(e.toString());
            }
        } finally {
            if (server != null) end(server);
        }
        synchronized (this) {
            if (worker != Thread.currentThread()) return;
            if (!active.isEmpty()) notifications.notify(2, note(R.string.failed).setAutoCancel(true).build());
            synchronized (log) {
                finish(String.join("\n", log));
            }
        }
    }

    private void finish(String why) {
        worker = null;
        url = null;
        error = why;
        active.clear();
        rest();
        stopSelf(lastStart);  // nie zatrzyma usługi, jeśli aplikacja właśnie poprosiła o nowy start
    }

    /** Zgłasza filmy galerii: sama nie zauważa plików zapisanych prosto do folderu. */
    private void scan(File folder) {
        File[] inside = folder.listFiles();
        if (inside == null) return;
        for (File f : inside) {
            if (f.isDirectory()) scan(f);
            else android.media.MediaScannerConnection.scanFile(this, new String[]{f.getPath()}, null, null);
        }
    }

    private void rest() {
        stopForeground(STOP_FOREGROUND_REMOVE);
        foreground = false;
        if (awake.isHeld()) awake.release();
    }

    /** Zamknięte wejście = koniec: serwer sam kończy wtedy yt-dlp i ffmpeg (quit_server w web/app.py). */
    private static void end(Process server) {
        try {
            server.getOutputStream().close();
            if (server.waitFor(2, TimeUnit.SECONDS)) return;
        } catch (IOException | InterruptedException ignored) {
        }
        server.destroyForcibly();
    }

    /** Pokazuje postęp i wynik zadań w powiadomieniach. Zwraca, czy coś jeszcze trwa. */
    private boolean poll(JSONArray jobs) throws JSONException {
        boolean busy = false;
        int progress = -1;
        for (int i = 0; i < jobs.length(); i++) {
            JSONObject job = jobs.getJSONObject(i);
            int id = job.getInt("id");
            String status = job.getString("status");
            if (status.equals("w trakcie") || status.equals("w kolejce")) {
                busy = true;
                active.add(id);
                if (status.equals("w trakcie")) progress = Math.max(progress, (int) job.optDouble("progress", -1));
            } else if (active.remove(id)) {
                scan(gallery);
                if (visible || status.equals("anulowane")) continue;
                JSONArray files = job.getJSONArray("files");
                boolean ok = status.equals("gotowe") && files.length() > 0;
                File file = new File(ok ? files.getJSONObject(0).getString("name") : "");
                String album = files.length() > 1 ? file.getParent() : null;
                String text = !ok ? job.getString("title").split(": ")[0] : album != null ? album : file.getName();
                notifications.notify(100 + id, note(ok ? R.string.done : R.string.failed).setContentText(text).setAutoCancel(true).build());
            }
        }
        if (busy) {
            awake.acquire(IDLE_MS);  // przedłużane co sekundę; samo wygasa, gdyby wątek padł
            Notification n = note(R.string.working).setOngoing(true).setOnlyAlertOnce(true).setProgress(100, progress, progress < 0).build();
            if (foreground) {
                if (progress != shown) notifications.notify(1, n);
            } else {
                try {
                    startForeground(1, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC);
                    foreground = true;
                } catch (IllegalStateException e) {  // za późno po wyjściu z aplikacji - spróbujemy znowu, gdy wróci na ekran
                    Log.w(TAG, "powiadomienie: " + e);
                }
            }
            shown = progress;
        } else if (foreground) {
            rest();
        }
        return busy;
    }

    private Notification.Builder note(int title) {
        Intent open = new Intent(this, MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        return new Notification.Builder(this, TAG)
                .setSmallIcon(R.drawable.ic_note)
                .setColor(getColor(R.color.accent))
                .setContentTitle(getString(title))
                .setContentIntent(PendingIntent.getActivity(this, 0, open, PendingIntent.FLAG_IMMUTABLE));
    }

    private static boolean answers(String home, String key) {
        try {
            return get(home + "/api/version", key).startsWith(TAG);
        } catch (IOException e) {
            return false;
        }
    }

    private static String get(String address, String key) throws IOException {
        HttpURLConnection c = (HttpURLConnection) new URL(address).openConnection();
        c.setConnectTimeout(5000);
        c.setReadTimeout(5000);
        c.setRequestProperty("Cookie", "mmt_k=" + key);
        try (BufferedReader r = new BufferedReader(new InputStreamReader(c.getInputStream()))) {
            return r.lines().collect(Collectors.joining("\n"));
        } finally {
            c.disconnect();
        }
    }

    /** Pierwszy wolny port z małego zakresu: strona pamięta swoje ustawienia osobno dla każdego portu. */
    private static int freePort() throws IOException {
        for (int port = 8765; ; port++) {
            try (ServerSocket s = new ServerSocket(port, 1, InetAddress.getByName("127.0.0.1"))) {
                return s.getLocalPort();
            } catch (IOException e) {
                if (port == 8774) throw e;
            }
        }
    }

    private static Process launch(Context c, File app, int port, String key, Deque<String> log) throws IOException {
        File packages = new File(c.getNoBackupFilesDir(), YoutubeDL.baseName + "/packages");
        File python = new File(packages, "python/usr");
        File tmp = new File(c.getCacheDir(), "tmp");  // przerwane zadania zostawiają tu pliki robocze, więc każdy start zaczyna od pustego
        delete(tmp);
        tmp.mkdirs();
        ProcessBuilder b = new ProcessBuilder(c.getApplicationInfo().nativeLibraryDir + "/libpython.so", "web/app.py")
                .directory(app).redirectErrorStream(true);
        Map<String, String> env = b.environment();
        env.put("LD_LIBRARY_PATH", python + "/lib:" + packages + "/ffmpeg/usr/lib");
        env.put("SSL_CERT_FILE", python + "/etc/tls/cert.pem");
        env.put("PYTHONHOME", python.getPath());
        env.put("PYTHONPATH", app + "/site");
        env.put("HOME", app.getPath());
        env.put("TMPDIR", tmp.getPath());
        env.put("XDG_CACHE_HOME", c.getCacheDir().getPath());
        env.put("MMT_ANDROID", media.getPath());
        env.put("MMT_GALLERY", gallery.getPath());
        env.put("MMT_KEY", key);
        env.put("PORT", String.valueOf(port));
        Process p = b.start();
        new Thread(() -> {
            try (BufferedReader r = new BufferedReader(new InputStreamReader(p.getInputStream()))) {
                for (String line; (line = r.readLine()) != null; ) {
                    synchronized (log) {
                        log.add(line);
                        if (log.size() > 15) log.remove();  // tyle mieści ekran błędu
                    }
                }
            } catch (IOException ignored) {  // proces skończony
            }
        }, "dziennik").start();
        return p;
    }

    /** Po instalacji i każdej aktualizacji rozpakowuje program na nowo; ustawienia i yt-dlp zostają. */
    private static synchronized File prepare(Context c) throws Exception {
        YoutubeDL.getInstance().init(c);  // rozpakowuje Pythona, FFmpeg.init - biblioteki ffmpeg
        FFmpeg.getInstance().init(c);
        File app = new File(c.getFilesDir(), "app");
        File tools = new File(app, "tools");
        SharedPreferences prefs = c.getSharedPreferences("app", MODE_PRIVATE);
        File downloads = Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS);
        File movies = Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_MOVIES);  // stąd filmy bierze galeria
        if (!prefs.contains("folder")) {  // każda instalacja ma swój: plików z poprzedniej Android nie da ani otworzyć, ani nadpisać
            String name = TAG;
            for (int n = 2; new File(downloads, name).exists() || new File(movies, name).exists(); n++) name = TAG + " " + n;
            prefs.edit().putString("folder", name).commit();
        }
        media = new File(downloads, prefs.getString("folder", TAG));
        gallery = new File(movies, prefs.getString("folder", TAG));
        long version = c.getPackageManager().getPackageInfo(c.getPackageName(), 0).lastUpdateTime;
        if (prefs.getLong("version", 0) != version) {
            delete(new File(app, "web"));
            delete(new File(app, "site"));
            try (ZipInputStream zip = new ZipInputStream(c.getAssets().open("app.zip"))) {
                for (ZipEntry e; (e = zip.getNextEntry()) != null; ) {
                    if (e.isDirectory()) continue;
                    File f = new File(app, e.getName());
                    f.getParentFile().mkdirs();
                    Files.copy(zip, f.toPath(), StandardCopyOption.REPLACE_EXISTING);
                }
            }
            new File(tools, "yt-dlp").setExecutable(true);  // inaczej web/app.py go nie znajdzie
            prefs.edit().putLong("version", version).commit();
        }
        File ytdlp = new File(tools, "yt-dlp.zip");
        if (!ytdlp.exists()) {  // tylko raz: potem sam się aktualizuje (ytdlp.py)
            File copy = new File(tools, "yt-dlp.kopia");
            Files.copy(new File(c.getNoBackupFilesDir(), YoutubeDL.baseName + "/yt-dlp/yt-dlp").toPath(), copy.toPath(), StandardCopyOption.REPLACE_EXISTING);
            copy.renameTo(ytdlp);
        }
        for (String name : new String[]{"ffmpeg", "ffprobe", "qjs"}) {  // folder z programami zmienia się z każdą aktualizacją aplikacji
            File link = new File(tools, name);
            link.delete();
            Os.symlink(c.getApplicationInfo().nativeLibraryDir + "/lib" + name + ".so", link.getPath());
        }
        return app;
    }

    private static void delete(File f) {
        File[] inside = f.listFiles();
        if (inside != null) for (File x : inside) delete(x);
        f.delete();
    }
}
