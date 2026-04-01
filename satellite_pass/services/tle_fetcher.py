import requests
import logging
from datetime import datetime, timezone
from typing import Optional
from models.satellite import TLEData

logger = logging.getLogger(__name__)

class TLEFetcher:
    """Fetches and caches TLE data from Celestrak or other sources"""
    
    def __init__(self, tle_url: str, norad_id: str):
        self.tle_url = tle_url
        self.norad_id = norad_id
        self.cached_tle: Optional[TLEData] = None
        self.last_fetch: Optional[datetime] = None
    
    def _parse_tle_text(self, tle_url:str, norad_id: str) -> TLEData:
        lines = [l.strip() for l in text.strip().splitlines() if l.strip()]

        # Parse TLE 
        if len(lines) >= 3:
            name = lines[0]
            line1 = lines[1]
            line2 = lines[2]
        elif len(lines) == 2:
            name = f"NORAD {self.norad_id}"
            line1 = lines[1]
            line2 = lines[2]
        else:
            raise ValueError("Invalid TLE Format")
        
        epoch_year = int(line1[18:20])
        epoch_day = int(line1[20:32])

        full_year = 2000 + epoch_year if epoch_year < 57 else 1900 + epoch_year
        epoch = datetime(full_year, 1,1, tzinfo=timezone.utc) + timedelta(days=epoch_day -1 )

        return TLEData(

            line1=line1, 
            line2=line2, 
            epoch=epoch, 
            satellite_name=name, 
            norad_id=self.norad_id
        )

    def _read_local_tle(self) -> Optional[TLEData]: 
        if not self.local_path: 
            return None
        p = Path(self.local_path)
        if not p.exists():
            logger.warning(f"Local TLE file not found !! at {p}")
            return None 
        
        if self.max_local_age_hours > 0:
            mtime = datetime.fromtimestamp(p.stat().st_mtime, tz=timezone.utc)
            age_h = (datetime.now(timezone.utc) - mtime).total_seconds()/3600 
            if age_h > self.max_local_age_hours:
                logger.warning(
                    f"Local TLE exists but is too old (age{age_h:.1f}h> {self.max_local_age_hours}h): {p}"
                )
                return None 
        try:
            text = p.read_text(encoding="utf-8")
            tle = self._parse_tle_text(text)
            logger.info(f"Loaded TLE from local file {p} (epoch:{tle.epoch})")
            return tle
        except Exception as e: 
            logger.error(f"Failed to read/parse local TLE file {p}:{e}")
            return None 
    
    def fetch_tle(self, force_refresh: bool = False) -> TLEData:
        """
        Fetch TLE data from source.
        Uses cache unless force_refresh=True or cache is older than 24 hours.
        """
        now = datetime.now(timezone.utc)
        
        # Return cached TLE if valid
        if (not force_refresh and 
            self.cached_tle is not None and 
            self.last_fetch is not None):
            age_hours = (now - self.last_fetch).total_seconds() / 3600
            if age_hours < 24:
                logger.info(f"Using cached TLE (age: {age_hours:.1f} hours)")
                return self.cached_tle
        
        logger.info(f"Fetching fresh TLE from {self.tle_url}")
        
        try:
            response = requests.get(self.tle_url, timeout=10)
            response.raise_for_status()

            tle_data = self._parse_tle_text(response.text)
            
            self.cached_tle = tle_data
            self.last_fetch = now 

            logger.info(f"Successfully fetched TLE for {tle_data.satellite_name}, epoch: {tle_data.epoch}")
            return tle_data
            
            
        except Exception as e:
            logger.error(f"Error fetching TLE: {e}")
            
            
            local_tle = self._read_local_tle()
            if local_tle is not None:
                self.cached_tle = local_tle
                self.last_fetch  = now 
                return local_tle

            if self.cached_tle is not None:
                logger.warning("Returning stale cached TLE due to fetch error")
                return self.cached_tle
            
            raise