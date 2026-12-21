# kotlinx.serialization: keep generated serializers.
-keepattributes *Annotation*, InnerClasses
-keepclassmembers class kotlinx.serialization.json.** { *** Companion; }
-keepclasseswithmembers class io.github.quezka.quire.** { kotlinx.serialization.KSerializer serializer(...); }

# Tesseract/Leptonica (OCR): native code binds to these classes and calls back by name.
-keep class com.googlecode.tesseract.android.** { *; }
-keep class com.googlecode.leptonica.android.** { *; }

# ml kit finds registrars by name + no-arg ctor ; r8 rm ctor -> gemini nano "unavailable" in release only (seen in herald)
-keep class * implements com.google.firebase.components.ComponentRegistrar { <init>(); }
-dontwarn com.google.mlkit.**
